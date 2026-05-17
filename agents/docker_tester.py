import subprocess
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

def docker_tester_node(state: AgentState):
    print("\n[8. Docker Tester] Building and testing Docker images...")
    services = state.get("services", [])
    statuses = state.get("docker_statuses", {})
    
    overall_status = "success"
    log_content = ""
    
    for service in services:
        name = service["name"]
        path = service["path"]
        
        # Skip if already successfully built in a previous loop
        if statuses.get(name) == "success":
            continue
            
        image_name = f"{name}-image:latest"
        print(f"--> Building image for [{name}]...")
        
        try:
            build_cmd = f"docker build -t {image_name} {path}"
            result = subprocess.run(build_cmd, shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            print(f"    ✅ Build successful for {name}")
            statuses[name] = "success"
        except subprocess.CalledProcessError as e:
            error_msg = f"Docker build failed for {name}:\n{e.stderr}"
            print(f"    ❌ Build failed: {error_msg}")
            statuses[name] = "failed"
            overall_status = "failed"
            log_content = error_msg
            break # Stop building the rest if one fails
            
    return {
        "docker_statuses": statuses,
        "docker_status": overall_status, # Legacy compatibility for graph routing
        "log_content": log_content
    }
