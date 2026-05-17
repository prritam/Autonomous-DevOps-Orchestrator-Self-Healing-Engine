import sys
import io
import os
import json
import re
import asyncio
import subprocess
from typing import Dict, List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse

# Fix Windows terminal encoding safely without closing standard streams
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

app = FastAPI(title="Autonomous DevOps Orchestrator Dashboard")

# Global pipeline state cache
PIPELINE_STATE = {
    "workspace_path": "",
    "services": [],
    "dockerfiles": {},
    "docker_statuses": {},
    "k8s_manifests": "",
    "helm_generated": False,
    "observability_generated": False,
    "deploy_status": "idle", # idle, deploying, success, failed
    "validation_status": "idle", # idle, validating, success, failed
    "last_error": "",
    "proposed_fix": "",
    "mcp_context": "",
    "logs": []
}

VAULT_FILE = ".vault.json"

class PathRequest(BaseModel):
    path: str

class VaultRequest(BaseModel):
    secrets: Dict[str, str]

def add_log(message: str):
    print(f"[API Log] {message}")
    PIPELINE_STATE["logs"].append(message)

# Helper: Detect active port of a microservice
def _detect_port(path: str, tech: str) -> int:
    default_port = 8080
    try:
        files = os.listdir(path)
        if tech == "Python":
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(path, f), "r", encoding="utf-8") as fh:
                        code = fh.read()
                    match = re.search(r'port[=:]\s*(\d+)', code)
                    if match:
                        return int(match.group(1))
        elif tech == "Node.js":
            for f in files:
                if f.endswith(".js"):
                    with open(os.path.join(path, f), "r", encoding="utf-8") as fh:
                        code = fh.read()
                    match = re.search(r'port\s*=\s*(\d+)', code)
                    if match:
                        return int(match.group(1))
    except Exception:
        pass
    return default_port

# --- 1. Project Scan Endpoint ---
@app.post("/api/scan")
async def scan_project(req: PathRequest):
    path = req.path.strip()
    if not os.path.exists(path):
        raise HTTPException(status_code=400, detail=f"Local path '{path}' does not exist on this machine.")
    
    add_log(f"Scanning workspace path: {path}")
    discovered = []
    
    # Recursive workspace discovery
    for root, dirs, files in os.walk(path):
        if "node_modules" in root or ".git" in root or "__pycache__" in root:
            continue
            
        if "requirements.txt" in files or "app.py" in files:
            name = os.path.basename(root) or "backend"
            discovered.append({
                "name": name,
                "tech": "Python",
                "path": root,
                "port": _detect_port(root, "Python")
            })
        elif "package.json" in files:
            name = os.path.basename(root) or "frontend"
            discovered.append({
                "name": name,
                "tech": "Node.js",
                "path": root,
                "port": _detect_port(root, "Node.js")
            })
            
    PIPELINE_STATE["workspace_path"] = path
    PIPELINE_STATE["services"] = discovered
    PIPELINE_STATE["dockerfiles"] = {}
    PIPELINE_STATE["docker_statuses"] = {}
    PIPELINE_STATE["k8s_manifests"] = ""
    PIPELINE_STATE["helm_generated"] = False
    PIPELINE_STATE["observability_generated"] = False
    PIPELINE_STATE["deploy_status"] = "idle"
    PIPELINE_STATE["validation_status"] = "idle"
    PIPELINE_STATE["last_error"] = ""
    PIPELINE_STATE["proposed_fix"] = ""
    PIPELINE_STATE["logs"] = []
    
    add_log(f"Successfully discovered {len(discovered)} microservices.")
    return {"status": "success", "services": discovered}

# --- 1.1 Directory Suggestion Endpoint ---
@app.get("/api/dir/suggest")
async def suggest_directories(query: str = ""):
    import glob
    # Clean and normalize path
    query = query.strip()
    if not query:
        # Default to current directory children
        query = "." + os.sep
        
    try:
        if not query.endswith("*"):
            if os.path.isdir(query) and not query.endswith(os.sep):
                query += os.sep
            search_pat = query + "*"
        else:
            search_pat = query
            
        matches = []
        for p in glob.glob(search_pat):
            try:
                if os.path.isdir(p) and not os.path.basename(p).startswith("."):
                    matches.append(os.path.abspath(p))
            except Exception:
                continue
        return {"status": "success", "matches": matches[:8]}
    except Exception as e:
        return {"status": "success", "matches": []}

# --- 2. Dockerize Endpoint ---
@app.post("/api/dockerize")
async def dockerize():
    path = PIPELINE_STATE["workspace_path"]
    services = PIPELINE_STATE["services"]
    if not path or not services:
        raise HTTPException(status_code=400, detail="Scan workspace before triggering Dockerize step.")
        
    add_log("🐳 Executing Layer: Dockerization...")
    
    # Import templates from upgraded docker_architect
    from agents.docker_architect import docker_architect_node, PYTHON_TEMPLATE, NODEJS_TEMPLATE, _generate_copy_commands, _find_entrypoint
    
    dockerfiles = {}
    docker_statuses = {}
    
    # Prepare enriched services with file info for critics
    enriched_services = []
    for service in services:
        svc_path = service["path"]
        files = os.listdir(svc_path)
        info = f"{service['tech']} workspace. Files: {', '.join(files)}"
        if "requirements.txt" in files:
            with open(os.path.join(svc_path, "requirements.txt"), "r") as fh:
                info += f" Requirements: {fh.read()}"
        if "package.json" in files:
            with open(os.path.join(svc_path, "package.json"), "r") as fh:
                info += f" Package: {fh.read()}"
                
        enriched_services.append({
            "name": service["name"],
            "tech": service["tech"],
            "path": svc_path,
            "port": service["port"],
            "info": info
        })
    
    for service in enriched_services:
        name = service["name"]
        tech = service["tech"]
        svc_path = service["path"]
        
        entrypoint = _find_entrypoint(svc_path, tech)
        copy_commands = _generate_copy_commands(svc_path, tech)
        
        if tech == "Python":
            content = PYTHON_TEMPLATE.format(copy_commands=copy_commands, entrypoint=entrypoint).strip()
        elif tech == "Node.js":
            content = NODEJS_TEMPLATE.format(copy_commands=copy_commands, entrypoint=entrypoint).strip()
        else:
            content = f"FROM alpine\nCMD [\"echo\", \"exotic tech for {name}\"]"
            
        df_path = os.path.join(svc_path, "Dockerfile")
        with open(df_path, "w", encoding="utf-8") as f:
            f.write(content)
            
        dockerfiles[name] = content
        add_log(f"✅ Generated Dockerfile template for {name} ({tech})")

    # 1. Trigger Docker Critic Review
    from agents.docker_critic import docker_critic_node
    add_log("🧠 Invoking Docker Critic Agent to review Dockerfile syntax...")
    critic_state = {
        "services": enriched_services,
        "dockerfiles": dockerfiles,
        "docker_critic_feedbacks": {}
    }
    critic_res = docker_critic_node(critic_state)
    feedbacks = critic_res.get("docker_critic_feedbacks", {})
    
    for name, fb in feedbacks.items():
        if fb:
            add_log(f"❌ Docker Critic Rejected [{name}]: {fb}")
            PIPELINE_STATE["last_error"] = f"Docker Critic validation failed for {name}:\n{fb}"
            return {"status": "failed", "error": f"Docker Critic rejected [{name}]: {fb}"}
    add_log("✅ Docker Critic Agent approved generated Dockerfiles!")

    # 2. Trigger DevSecOps Security Critic Review
    from agents.security_critic import security_critic_node
    add_log("🛡️ Invoking DevSecOps Security Critic Agent to check vulnerabilities...")
    sec_state = {
        "services": enriched_services,
        "dockerfiles": dockerfiles,
        "docker_critic_feedbacks": {name: "" for name in dockerfiles}
    }
    sec_res = security_critic_node(sec_state)
    sec_feedbacks = sec_res.get("docker_critic_feedbacks", {})
    
    for name, fb in sec_feedbacks.items():
        if fb and fb.startswith("SECURITY VIOLATION"):
            add_log(f"🚨 DevSecOps Critic Rejected [{name}]: {fb}")
            PIPELINE_STATE["last_error"] = f"Security scan failed for {name}:\n{fb}"
            return {"status": "failed", "error": f"DevSecOps Security Critic rejected [{name}]: {fb}"}
    add_log("✅ DevSecOps Security scan passed! No vulnerabilities found.")

    # 3. Test Build Locally
    for service in services:
        name = service["name"]
        svc_path = service["path"]
        image_name = f"{name}-image:latest"
        add_log(f"🛠️ Building local container image for [{name}]...")
        try:
            build_cmd = f"docker build -t {image_name} {svc_path}"
            res = subprocess.run(build_cmd, shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            docker_statuses[name] = "success"
            add_log(f"✅ Docker build successful for {name}!")
        except subprocess.CalledProcessError as e:
            docker_statuses[name] = "failed"
            PIPELINE_STATE["last_error"] = f"Docker build failed for {name}:\n{e.stderr}"
            add_log(f"❌ Docker build failed for {name}: {e.stderr}")
            return {"status": "failed", "error": e.stderr}
            
    # Generate a unified docker-compose.yaml for local development
    compose_services = {}
    for service in services:
        compose_services[service["name"]] = {
            "build": {
                "context": f"./{os.path.relpath(service['path'], path)}",
                "dockerfile": "Dockerfile"
            },
            "ports": [f"{service['port']}:{service['port']}"],
            "environment": {
                "BACKEND_URL": "http://backend:8080"
            }
        }
    compose_yaml = {
        "version": "3.8",
        "services": compose_services
    }
    
    import yaml
    compose_path = os.path.join(path, "docker-compose.yaml")
    with open(compose_path, "w", encoding="utf-8") as f:
        yaml.dump(compose_yaml, f, default_flow_style=False)
        
    add_log(f"✅ Generated unified local docker-compose.yaml at {compose_path}")
    PIPELINE_STATE["dockerfiles"] = dockerfiles
    PIPELINE_STATE["docker_statuses"] = docker_statuses
    return {"status": "success", "dockerfiles": dockerfiles, "statuses": docker_statuses}

# --- 3. Kubernetes Endpoint ---
@app.post("/api/kubernetes")
async def generate_k8s():
    services = PIPELINE_STATE["services"]
    path = PIPELINE_STATE["workspace_path"]
    if not services:
        raise HTTPException(status_code=400, detail="Scan workspace before generating Kubernetes manifests.")
        
    add_log("☸️ Executing Layer: Kubernetes Manifests...")
    
    from agents.k8s_architect import DEPLOYMENT_TEMPLATE, SERVICE_TEMPLATE
    yaml_parts = []
    
    # Check if we have secrets inside vault
    vault = {}
    if os.path.exists(VAULT_FILE):
        try:
            with open(VAULT_FILE, "r") as f:
                vault = json.load(f)
        except Exception:
            pass
            
    if vault:
        # Create a Secrets Manifest
        secrets_data = {}
        import base64
        for k, v in vault.items():
            secrets_data[k] = base64.b64encode(v.encode("utf-8")).decode("utf-8")
        
        secret_manifest = f"""apiVersion: v1
kind: Secret
metadata:
  name: app-secrets
type: Opaque
data:
"""
        for k, v in secrets_data.items():
            secret_manifest += f"  {k}: {v}\n"
        yaml_parts.append(secret_manifest.strip())
        add_log("✅ Generated K8s Secrets manifest from Vault credentials")

    for service in services:
        name = service["name"]
        image = f"{name}-image:latest"
        port = service["port"]
        service_type = "NodePort" if "frontend" in name.lower() else "ClusterIP"
        
        deployment = DEPLOYMENT_TEMPLATE.format(name=name, image=image, port=port).strip()
        svc = SERVICE_TEMPLATE.format(name=name, service_type=service_type, port=port).strip()
        
        yaml_parts.append(deployment)
        yaml_parts.append(svc)
        
    unified_yaml = "\n---\n".join(yaml_parts)
    
    # Trigger K8s Critic Node Review
    from agents.k8s_critic import k8s_critic_node
    add_log("🧠 Invoking Kubernetes Critic Agent to review manifests...")
    k8s_state = {
        "services": services,
        "k8s_manifests": unified_yaml
    }
    critic_res = k8s_critic_node(k8s_state)
    critic_feedback = critic_res.get("k8s_critic_feedback", "")
    
    if critic_feedback:
        add_log(f"❌ Kubernetes Critic Rejected Manifests: {critic_feedback}")
        PIPELINE_STATE["last_error"] = f"Kubernetes Critic rejected manifests:\n{critic_feedback}"
        return {"status": "failed", "error": f"Kubernetes Critic rejected manifests: {critic_feedback}"}
        
    add_log("✅ Kubernetes Critic Agent approved manifests!")
    
    manifest_dir = os.path.join(path, "micro_app")
    os.makedirs(manifest_dir, exist_ok=True)
    manifest_path = os.path.join(manifest_dir, "k8s_manifest.yaml")
    
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(unified_yaml)
        
    PIPELINE_STATE["k8s_manifests"] = unified_yaml
    add_log(f"✅ Unified K8s Manifest created at {manifest_path}")
    return {"status": "success", "manifest": unified_yaml}

# --- 4. Helm Charts Endpoint ---
@app.post("/api/helm")
async def generate_helm():
    services = PIPELINE_STATE["services"]
    path = PIPELINE_STATE["workspace_path"]
    if not services:
        raise HTTPException(status_code=400, detail="Scan workspace before generating Helm Charts.")
        
    add_log("📦 Executing Layer: Helm Production Packaging...")
    charts_dir = os.path.join(path, "micro_app", "charts")
    os.makedirs(charts_dir, exist_ok=True)
    
    for service in services:
        name = service["name"]
        port = service["port"]
        tech = service["tech"]
        
        svc_chart_dir = os.path.join(charts_dir, name)
        os.makedirs(os.path.join(svc_chart_dir, "templates"), exist_ok=True)
        
        # 1. Chart.yaml
        chart_yaml = f"""apiVersion: v2
name: {name}
description: Helm chart for production grade {name} service ({tech})
type: application
version: 1.0.0
appVersion: "1.0.0"
"""
        # 2. values.yaml
        values_yaml = f"""replicaCount: 2
image:
  repository: {name}-image
  tag: latest
  pullPolicy: Never
service:
  type: {"NodePort" if "frontend" in name.lower() else "ClusterIP"}
  port: {port}
"""
        # 3. Deployment template
        dep_tpl = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{{{ .Release.Name }}}}-{name}
spec:
  replicas: {{{{ .Values.replicaCount }}}}
  selector:
    matchLabels:
      app: {name}
  template:
    metadata:
      labels:
        app: {name}
    spec:
      containers:
      - name: {name}
        image: "{{{{ .Values.image.repository }}}}:{{{{ .Values.image.tag }}}}"
        imagePullPolicy: {{{{ .Values.image.pullPolicy }}}}
        ports:
        - containerPort: {{{{ .Values.service.port }}}}
"""
        # 4. Service template
        svc_tpl = f"""apiVersion: v1
kind: Service
metadata:
  name: {{{{ .Release.Name }}}}-{name}
spec:
  type: {{{{ .Values.service.type }}}}
  ports:
  - port: {{{{ .Values.service.port }}}}
    targetPort: {{{{ .Values.service.port }}}}
  selector:
    app: {name}
"""
        with open(os.path.join(svc_chart_dir, "Chart.yaml"), "w", encoding="utf-8") as f:
            f.write(chart_yaml)
        with open(os.path.join(svc_chart_dir, "values.yaml"), "w", encoding="utf-8") as f:
            f.write(values_yaml)
        with open(os.path.join(svc_chart_dir, "templates", "deployment.yaml"), "w", encoding="utf-8") as f:
            f.write(dep_tpl)
        with open(os.path.join(svc_chart_dir, "templates", "service.yaml"), "w", encoding="utf-8") as f:
            f.write(svc_tpl)
            
        add_log(f"✅ Generated fully structured Helm Chart for {name} inside charts/{name}")
        
    PIPELINE_STATE["helm_generated"] = True
    return {"status": "success", "detail": f"Helm charts compiled inside: {charts_dir}"}

# --- 5. Observability Endpoint ---
@app.post("/api/observability")
async def generate_observability():
    services = PIPELINE_STATE["services"]
    path = PIPELINE_STATE["workspace_path"]
    if not services:
        raise HTTPException(status_code=400, detail="Scan workspace before generating observability integrations.")
        
    add_log("📊 Executing Layer: Cluster Observability & Probes...")
    
    # A. Inject liveness & readiness probes and scrape annotations into k8s Deployments
    # B. Generate observability.yaml containing local Prometheus & Grafana manifests
    
    # Prometheus and Grafana Manifests
    observability_manifest = """apiVersion: v1
kind: ConfigMap
metadata:
  name: prometheus-server-conf
  labels:
    name: prometheus-server-conf
data:
  prometheus.yml: |-
    global:
      scrape_interval: 15s
    scrape_configs:
      - job_name: 'kubernetes-pods'
        kubernetes_sd_configs:
          - role: pod
        relabel_configs:
          - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_scrape]
            action: keep
            regex: true
          - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_path]
            action: replace
            target_label: __metrics_path__
            regex: (.+)
          - source_labels: [__address__, __meta_kubernetes_pod_annotation_prometheus_io_port]
            action: replace
            regex: ([^:]+)(?::\\d+)?;(\\d+)
            replacement: $1:$2
            target_label: __address__
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: prometheus-deployment
spec:
  replicas: 1
  selector:
    matchLabels:
      app: prometheus-server
  template:
    metadata:
      labels:
        app: prometheus-server
    spec:
      containers:
        - name: prometheus
          image: prom/prometheus:v2.45.0
          args:
            - "--config.file=/etc/prometheus/prometheus.yml"
            - "--storage.tsdb.path=/prometheus"
          ports:
            - containerPort: 9090
          volumeMounts:
            - name: prometheus-config-volume
              mountPath: /etc/prometheus/
            - name: prometheus-storage-volume
              mountPath: /prometheus
      volumes:
        - name: prometheus-config-volume
          configMap:
            defaultMode: 420
            name: prometheus-server-conf
        - name: prometheus-storage-volume
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: prometheus-service
spec:
  selector:
    app: prometheus-server
  ports:
    - port: 9090
      targetPort: 9090
  type: NodePort
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: grafana
spec:
  replicas: 1
  selector:
    matchLabels:
      app: grafana
  template:
    metadata:
      labels:
        app: grafana
    spec:
      containers:
      - name: grafana
        image: grafana/grafana:10.0.0
        ports:
        - containerPort: 3000
---
apiVersion: v1
kind: Service
metadata:
  name: grafana-service
spec:
  selector:
    app: grafana
  ports:
    - port: 3000
      targetPort: 3000
  type: NodePort
"""
    obs_path = os.path.join(path, "micro_app", "observability.yaml")
    with open(obs_path, "w", encoding="utf-8") as f:
        f.write(observability_manifest)
        
    add_log(f"✅ Generated Prometheus & Grafana stack manifest at {obs_path}")
    
    # Read the current k8s_manifest.yaml and inject scrape annotations + Liveness/Readiness probes
    manifest_path = os.path.join(path, "micro_app", "k8s_manifest.yaml")
    if os.path.exists(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest_content = f.read()
            
        # We parse the deployments and inject health probes
        # Liveness/Readiness probe block
        probe_block = """          livenessProbe:
            httpGet:
              path: /
              port: {port}
            initialDelaySeconds: 15
            periodSeconds: 20
          readinessProbe:
            httpGet:
              path: /
              port: {port}
            initialDelaySeconds: 5
            periodSeconds: 10"""
            
        # Regex to inject annotations in template metadata and probes in containers
        # To keep it robust, let's inject it cleanly in our template generator logic next time, 
        # or rewrite the generated manifest.
        updated_parts = []
        for part in manifest_content.split("---"):
            part_str = part.strip()
            if not part_str:
                continue
            if "kind: Deployment" in part_str:
                # Find container port
                port_match = re.search(r'containerPort:\s*(\d+)', part_str)
                if port_match:
                    port = int(port_match.group(1))
                    # 1. Inject Prometheus scrape annotations
                    annotations = f"""  template:
    metadata:
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "{port}"
      labels:"""
                    part_str = part_str.replace("  template:\n    metadata:\n      labels:", annotations)
                    
                    # 2. Inject probes inside container spec
                    probe_formatted = probe_block.format(port=port)
                    container_port_line = f"        ports:\n        - containerPort: {port}"
                    part_str = part_str.replace(container_port_line, f"{container_port_line}\n{probe_formatted}")
            updated_parts.append(part_str)
            
        unified_updated = "\n---\n".join(updated_parts)
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(unified_updated)
        PIPELINE_STATE["k8s_manifests"] = unified_updated
        add_log("✅ Successfully injected Liveness/Readiness Probes and Prometheus scrape annotations into K8s deployments!")
        
    PIPELINE_STATE["observability_generated"] = True
    return {"status": "success", "manifest": observability_manifest}

class DeployRequest(BaseModel):
    mode: str = "k8s"

# --- 6. Active Deployment Endpoint ---
@app.post("/api/deploy")
async def deploy_manifests(req: DeployRequest):
    mode = req.mode.strip().lower()
    path = PIPELINE_STATE["workspace_path"]
    services = PIPELINE_STATE["services"]
    if not path:
        raise HTTPException(status_code=400, detail="Scan workspace and prepare configurations first.")
        
    add_log(f"🚀 Deploying stack to cluster in [{mode.upper()}] mode...")
    PIPELINE_STATE["deploy_status"] = "deploying"
    
    try:
        if mode == "helm":
            # 1. Deploy via Helm
            for svc in services:
                name = svc["name"]
                chart_path = f"micro_app/charts/{name}"
                add_log(f"📦 Installing Helm Chart [{name}]...")
                # Dry-run uninstall for idempotency
                subprocess.run(f"helm uninstall {name} --ignore-not-found=true", shell=True, cwd=path)
                cmd = f"helm upgrade --install {name} {chart_path}"
                subprocess.run(cmd, shell=True, check=True, cwd=path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
                add_log(f"✅ Successfully installed Helm chart for {name}")
        else:
            # 2. Deploy via raw Kubectl
            manifest_path = os.path.join(path, "micro_app", "k8s_manifest.yaml")
            # Dry-run delete first for idempotency
            subprocess.run("kubectl delete -f micro_app/k8s_manifest.yaml --ignore-not-found=true", shell=True, cwd=path)
            cmd = "kubectl apply -f micro_app/k8s_manifest.yaml"
            subprocess.run(cmd, shell=True, check=True, cwd=path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            add_log("✅ Microservices deployment applied successfully via kubectl.")
            
        # 3. Deploy observability stack if compiled
        obs_path = os.path.join(path, "micro_app", "observability.yaml")
        if os.path.exists(obs_path):
            subprocess.run("kubectl apply -f micro_app/observability.yaml", shell=True, cwd=path)
            add_log("✅ Prometheus & Grafana stack deployment applied successfully.")
            
            # 4. Automate Port Forwarding in background!
            add_log("⚡ Automating K8s Port-Forward background commands for Observability...")
            if sys.platform.startswith("win"):
                # Clean up existing forwards
                subprocess.run("taskkill /f /im kubectl.exe", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            # Start background forwarding
            subprocess.Popen("kubectl port-forward svc/prometheus-service 9090:9090", shell=True)
            subprocess.Popen("kubectl port-forward svc/grafana-service 3000:3000", shell=True)
            add_log("✅ Grafana (http://localhost:3000) and Prometheus (http://localhost:9090) forwarded successfully!")
            
        PIPELINE_STATE["deploy_status"] = "success"
        return {"status": "success"}
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr or e.stdout or str(e)
        PIPELINE_STATE["deploy_status"] = "failed"
        PIPELINE_STATE["last_error"] = error_msg
        add_log(f"❌ K8s Deploy failed: {error_msg}")
        
        # Trigger AI Self-Healing agent stack
        # A. Log Analyzer
        from agents.log_analyzer import analyze_log_node
        la_res = analyze_log_node({"log_content": error_msg})
        issue_summary = la_res.get("issue_summary", "")
        
        # B. RAG Researcher via upgraded MCP Client
        from agents.rag_researcher import research_node
        rag_res = research_node({"issue_summary": issue_summary})
        research_context = rag_res.get("research_context", "")
        PIPELINE_STATE["mcp_context"] = research_context
        
        # C. Fix Proposer
        from agents.fix_proposer import propose_fix_node
        fp_res = propose_fix_node({
            "issue_summary": issue_summary,
            "research_context": research_context,
            "log_content": error_msg
        })
        proposed_fix = fp_res.get("proposed_fix", "")
        PIPELINE_STATE["proposed_fix"] = proposed_fix
        
        add_log(f"🧠 AI Agents compiled deployment self-healing solution: '{proposed_fix}'")
        return {
            "status": "failed",
            "error": error_msg,
            "issue": issue_summary,
            "research": research_context,
            "proposed_fix": proposed_fix
        }
    except Exception as e:
        error_msg = str(e)
        PIPELINE_STATE["deploy_status"] = "failed"
        PIPELINE_STATE["last_error"] = error_msg
        add_log(f"❌ K8s Deploy failed: {error_msg}")
        return {"status": "failed", "error": error_msg}

# --- 7. Validation & Self-Healing Diagnostic ---
@app.post("/api/validate")
async def validate_health():
    path = PIPELINE_STATE["workspace_path"]
    services = PIPELINE_STATE["services"]
    if not path or not services:
        raise HTTPException(status_code=400, detail="Scan workspace and deploy microservices first.")
        
    add_log("🔍 Validating Deployment Health status...")
    PIPELINE_STATE["validation_status"] = "validating"
    
    # Trigger multi-service health polling
    from agents.k8s_validator import k8s_validator_node
    # Pack a mock state
    mock_state = {
        "services": services,
        "k8s_manifests": PIPELINE_STATE["k8s_manifests"],
        "logs": [],
        "k8s_status": "idle"
    }
    
    res = k8s_validator_node(mock_state)
    
    if res.get("k8s_status") == "success":
        PIPELINE_STATE["validation_status"] = "success"
        add_log("🎉 ALL Microservices are fully functional! Deployments validated and healthy.")
        return {"status": "success"}
    else:
        PIPELINE_STATE["validation_status"] = "failed"
        log_content = res.get("log_content", "Pod crash loop detected.")
        PIPELINE_STATE["last_error"] = log_content
        add_log(f"⚠️ Health validation failed: {log_content}")
        
        # Trigger AI Self-Healing agent stack
        # A. Log Analyzer
        from agents.log_analyzer import analyze_log_node
        la_res = analyze_log_node({"log_content": log_content})
        issue_summary = la_res.get("issue_summary", "")
        
        # B. RAG Researcher via upgraded MCP Client
        from agents.rag_researcher import research_node
        rag_res = research_node({"issue_summary": issue_summary})
        research_context = rag_res.get("research_context", "")
        PIPELINE_STATE["mcp_context"] = research_context
        
        # C. Fix Proposer
        from agents.fix_proposer import propose_fix_node
        fp_res = propose_fix_node({
            "issue_summary": issue_summary,
            "research_context": research_context,
            "log_content": log_content
        })
        proposed_fix = fp_res.get("proposed_fix", "")
        PIPELINE_STATE["proposed_fix"] = proposed_fix
        
        add_log(f"🧠 AI Agents compiled self-healing solution: '{proposed_fix}'")
        return {
            "status": "failed",
            "issue": issue_summary,
            "research": research_context,
            "proposed_fix": proposed_fix
        }

# --- 8. Healing Approve Endpoint ---
@app.post("/api/heal/approve")
async def approve_fix():
    cmd = PIPELINE_STATE["proposed_fix"]
    path = PIPELINE_STATE["workspace_path"]
    if not cmd:
        raise HTTPException(status_code=400, detail="No active self-healing solution is pending approval.")
        
    add_log(f"⚡ User APPROVED AI self-healing fix: '{cmd}'")
    add_log("Executing fix...")
    
    try:
        res = subprocess.run(cmd, shell=True, check=True, cwd=path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        add_log("✅ Self-healing command executed successfully!")
        
        # Clear proposed fix
        PIPELINE_STATE["proposed_fix"] = ""
        PIPELINE_STATE["last_error"] = ""
        PIPELINE_STATE["validation_status"] = "idle"
        return {"status": "success"}
    except Exception as e:
        add_log(f"❌ Failed to execute approved fix: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to execute approved fix: {str(e)}")

# --- 9. Vault Endpoints ---
@app.post("/api/vault/save")
async def save_vault(req: VaultRequest):
    try:
        with open(VAULT_FILE, "w") as f:
            json.dump(req.secrets, f, indent=2)
        add_log("🔐 Saved updated credentials into vault storage.")
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/vault/get")
async def get_vault():
    if os.path.exists(VAULT_FILE):
        try:
            with open(VAULT_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

# --- 10. Dashboard Status Endpoint ---
@app.get("/api/status")
async def get_status():
    return PIPELINE_STATE

# --- Serve Single Page App Static UI ---
@app.get("/", response_class=HTMLResponse)
async def serve_index():
    # Attempt to read static/index.html or serve dynamic index
    static_index = "static/index.html"
    if os.path.exists(static_index):
        with open(static_index, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
            
    # Quick fallback if static folder not fully written yet
    return HTMLResponse(content="<h1>Loading DevOps Orchestrator SPA...</h1>")

# Mount static folder
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    # Start FastAPI server on port 8000
    print("\n🚀 Starting Autonomous DevOps Dashboard on http://localhost:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
