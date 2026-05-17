import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

# --- Deterministic K8s Templates ---

DEPLOYMENT_TEMPLATE = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
spec:
  replicas: 2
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
        image: {image}
        imagePullPolicy: Never
        ports:
        - containerPort: {port}
"""

SERVICE_TEMPLATE = """apiVersion: v1
kind: Service
metadata:
  name: {name}
spec:
  type: {service_type}
  selector:
    app: {name}
  ports:
  - port: {port}
    targetPort: {port}
"""

def _detect_port(service):
    """Read the source code to detect which port the app listens on."""
    path = service["path"]
    tech = service["tech"]
    
    # Default ports
    default_port = 8080
    
    files = os.listdir(path)
    
    if tech == "Python":
        for f in files:
            if f.endswith(".py"):
                try:
                    with open(os.path.join(path, f), "r") as fh:
                        code = fh.read()
                    # Look for port patterns like app.run(port=5000) or :5000
                    import re
                    match = re.search(r'port[=:]\s*(\d+)', code)
                    if match:
                        return int(match.group(1))
                except Exception:
                    pass
    
    elif tech == "Node.js":
        for f in files:
            if f.endswith(".js"):
                try:
                    with open(os.path.join(path, f), "r") as fh:
                        code = fh.read()
                    import re
                    match = re.search(r'port\s*=\s*(\d+)', code)
                    if match:
                        return int(match.group(1))
                except Exception:
                    pass
    
    return default_port

def k8s_architect_node(state: AgentState):
    print("\n[9. Kubernetes Architect] Generating Unified Microservices Manifests...")
    services = state.get("services", [])
    critic_feedback = state.get("k8s_critic_feedback", "")
    
    yaml_parts = []
    
    for service in services:
        name = service["name"]
        image = f"{name}-image:latest"
        port = _detect_port(service)
        
        # Determine service type: frontend gets NodePort, backend gets ClusterIP
        if "frontend" in name.lower():
            service_type = "NodePort"
        else:
            service_type = "ClusterIP"
        
        print(f"--> Generating K8s resources for [{name}] (Port: {port}, Type: {service_type})")
        
        deployment = DEPLOYMENT_TEMPLATE.format(name=name, image=image, port=port).strip()
        svc = SERVICE_TEMPLATE.format(name=name, service_type=service_type, port=port).strip()
        
        yaml_parts.append(deployment)
        yaml_parts.append(svc)
    
    unified_yaml = "\n---\n".join(yaml_parts)
    
    manifest_path = "micro_app/k8s_manifest.yaml"
    with open(manifest_path, "w") as f:
        f.write(unified_yaml)
        
    print(f"    ✅ Unified K8s Manifest generated at {manifest_path}")
    
    return {"k8s_manifests": unified_yaml}
