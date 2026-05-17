import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState, ServiceInfo

def workspace_analyzer_node(state: AgentState):
    print("\n[6. Workspace Analyzer] Scanning project directory for Microservices...")
    
    target_dir = "micro_app"
    
    if not os.path.exists(target_dir):
        print(f"--> Directory '{target_dir}' not found.")
        return {"services": []}
    
    services = []
    
    for item in os.listdir(target_dir):
        service_path = os.path.join(target_dir, item)
        if os.path.isdir(service_path):
            files = os.listdir(service_path)
            
            tech = "Unknown"
            info = f"Service: {item}\nFiles present: {', '.join(files)}\n"
            
            if "package.json" in files:
                tech = "Node.js"
                info += "Architecture detected: Node.js/Frontend (package.json found).\n"
            elif "requirements.txt" in files:
                tech = "Python"
                info += "Architecture detected: Python/Backend (requirements.txt found).\n"
                
            services.append({
                "name": item,
                "path": service_path,
                "tech": tech,
                "info": info
            })
            print(f"--> Detected Microservice: [{item}] ({tech})")

    # Initialize dictionaries for the downstream nodes
    return {
        "services": services,
        "dockerfiles": {},
        "docker_critic_feedbacks": {},
        "docker_statuses": {}
    }
