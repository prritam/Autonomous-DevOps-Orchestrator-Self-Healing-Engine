import subprocess
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

def k8s_deployer_node(state: AgentState):
    print("\n[10. Kubernetes Deployer] Deploying to Local Kubernetes...")
    manifest_path = "micro_app/k8s_manifest.yaml"
    
    if not os.path.exists(manifest_path):
        return {"deployment_status": "failed", "log_content": "K8s Manifest file not found."}
        
    try:
        print("--> Cleaning up previous deployments...")
        delete_cmd = f"kubectl delete -f {manifest_path} --ignore-not-found"
        subprocess.run(delete_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        
        # Apply the manifest with validation turned off to avoid OpenAPI download errors
        apply_cmd = f"kubectl apply -f {manifest_path} --validate=false"
        result = subprocess.run(apply_cmd, shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        print("--> Kubernetes apply successful:")
        print(result.stdout)
        
        return {"deployment_status": "success"}
        
    except subprocess.CalledProcessError as e:
        print(f"--> Kubernetes deploy failed:\n{e.stderr}")
        return {
            "deployment_status": "failed",
            "log_content": f"Kubernetes deploy failed with error: {e.stderr}"
        }
