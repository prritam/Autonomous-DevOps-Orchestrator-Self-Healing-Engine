import subprocess
import time
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

def k8s_validator_node(state: AgentState):
    print("\n[11. Kubernetes Validator] Verifying Deployment Health...")
    services = state.get("services", [])
    names = [s['name'] for s in services]
    
    # We will poll Kubernetes for up to 60 seconds to watch the pod lifecycle
    max_attempts = 12
    print("--> Waiting for pods to schedule and start...")
    
    for attempt in range(max_attempts):
        time.sleep(5)
        try:
            result = subprocess.run("kubectl get pods", shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            output = result.stdout
            
            # 1. Did it crash?
            if "CrashLoopBackOff" in output or "Error" in output or "ImagePullBackOff" in output:
                print("\n--> 🚨 Pod crash detected! Fetching logs for self-healing...")
                
                # Find the exact pod name that is crashing
                lines = output.strip().split('\n')[1:] # Skip header
                bad_pod = None
                for line in lines:
                    if "CrashLoopBackOff" in line or "Error" in line or "ImagePullBackOff" in line:
                        bad_pod = line.split()[0]
                        break
                
                if bad_pod:
                    log_result = subprocess.run(f"kubectl logs {bad_pod}", shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
                    pod_logs = log_result.stdout or log_result.stderr
                    
                    error_msg = f"Kubernetes Pod {bad_pod} failed with status:\n{output}\nLogs:\n{pod_logs}"
                    return {
                        "deployment_status": "failed",
                        "log_content": error_msg
                    }
                    
            # 2. Is it fully running and ready?
            if "Running" in output and "0/1" not in output and "0/2" not in output:
                print(f"\n--> ✅ Pods are Running and Ready!")
                break
                
            # 3. Still creating/pending
            print(f"--> Status: Still starting... (Attempt {attempt+1}/{max_attempts})")
            
        except subprocess.CalledProcessError as e:
            pass # ignore temporary kubectl errors
            
    else:
        # If loop finishes without breaking
        return {
            "deployment_status": "failed",
            "log_content": "Deployment timed out. Pods did not become Ready within 60 seconds."
        }
        
    # Check for Services (Fixed indentation so it actually runs!)
    svc_result = subprocess.run("kubectl get svc", shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    
    for name in names:
        if name not in svc_result.stdout:
            print(f"--> ⚠️ WARNING: No Kubernetes Service found for {name}.")
            return {
                "deployment_status": "failed",
                "log_content": f"The application deployed successfully, but there is no Kubernetes Service configured for '{name}'. Generate a Service YAML."
            }
        
    print("\n🎉 === MULTI-SERVICE DEPLOYMENT COMPLETE & ONLINE === 🎉")
    print("Your microservices are running! You can port-forward to access them:")
    for name in names:
        print(f"kubectl port-forward service/{name} 8080:8080")
    
    return {"deployment_status": "success"}
