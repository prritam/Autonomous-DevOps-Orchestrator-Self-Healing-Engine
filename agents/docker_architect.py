import re
import os
import sys
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

llm = ChatOllama(model="llama2", temperature=0.1)

# --- Deterministic Dockerfile Templates ---
# These are battle-tested and will NEVER hallucinate.

PYTHON_TEMPLATE = """FROM python:3.9-slim

WORKDIR /app

{copy_commands}

RUN pip install --no-cache-dir -r requirements.txt

CMD ["python", "{entrypoint}"]
"""

NODEJS_TEMPLATE = """FROM node:18-alpine

WORKDIR /app

COPY package*.json ./
RUN npm install --production

{copy_commands}

CMD ["node", "{entrypoint}"]
"""

def _find_entrypoint(path, tech):
    """Detect the main entrypoint file for a service."""
    files = os.listdir(path)
    
    if tech == "Python":
        # Priority: app.py > main.py > server.py > first .py file
        for candidate in ["app.py", "main.py", "server.py"]:
            if candidate in files:
                return candidate
        for f in files:
            if f.endswith(".py"):
                return f
        return "app.py"
    
    elif tech == "Node.js":
        # Priority: server.js > index.js > app.js > first .js file
        for candidate in ["server.js", "index.js", "app.js"]:
            if candidate in files:
                return candidate
        for f in files:
            if f.endswith(".js"):
                return f
        return "index.js"
    
    return "app.py"

def _generate_copy_commands(path, tech):
    """Generate COPY commands for all source files (excluding deps and Dockerfile)."""
    files = os.listdir(path)
    skip_files = {"Dockerfile", ".dockerignore", "node_modules", "__pycache__", 
                  "package.json", "package-lock.json", "k8s_manifest.yaml"}
    
    copy_lines = []
    for f in files:
        if f not in skip_files and not os.path.isdir(os.path.join(path, f)):
            copy_lines.append(f"COPY {f} .")
    
    return "\n".join(copy_lines)

def docker_architect_node(state: AgentState):
    print("\n[7. Docker Architect] Generating Dockerfiles for microservices...")
    services = state.get("services", [])
    dockerfiles = state.get("dockerfiles", {})
    feedbacks = state.get("docker_critic_feedbacks", {})
    
    for service in services:
        name = service["name"]
        tech = service["tech"]
        path = service["path"]
        
        # If we already have a valid Dockerfile (no feedback), skip regeneration
        if name in dockerfiles and name in feedbacks and not feedbacks[name]:
            continue
            
        critic_feedback = feedbacks.get(name, "")
        
        print(f"--> Designing Dockerfile for [{name}] ({tech})...")
        
        entrypoint = _find_entrypoint(path, tech)
        copy_commands = _generate_copy_commands(path, tech)
        
        # Use TEMPLATES for known tech, LLM only for unknown
        if tech == "Python":
            content = PYTHON_TEMPLATE.format(
                copy_commands=copy_commands,
                entrypoint=entrypoint
            ).strip()
            print(f"    ✅ Generated from Python template")
            
        elif tech == "Node.js":
            content = NODEJS_TEMPLATE.format(
                copy_commands=copy_commands,
                entrypoint=entrypoint
            ).strip()
            print(f"    ✅ Generated from Node.js template")
            
        else:
            # ONLY use LLM for unknown/exotic technologies
            print(f"    ⚠️ Unknown tech '{tech}', falling back to LLM...")
            actual_files = os.listdir(path)
            files_list = ", ".join(actual_files)
            
            prompt = f"""You are a DevOps Architect. Write ONLY a valid Dockerfile. No explanations.

Microservice: {name}
Files on disk: {files_list}

Dockerfile:
"""
            if critic_feedback:
                prompt += f"\nCRITICAL FEEDBACK: {critic_feedback}\n"
            
            response = llm.invoke([HumanMessage(content=prompt)])
            content = response.content.strip()
            
            match = re.search(r'```(?:docker|Dockerfile)?\n(.*?)```', content, re.DOTALL | re.IGNORECASE)
            if match:
                content = match.group(1).strip()
        
        dockerfile_path = os.path.join(path, "Dockerfile")
        
        with open(dockerfile_path, "w") as f:
            f.write(content)
            
        print(f"    📄 Saved to {dockerfile_path}")
        
        dockerfiles[name] = content
        
    return {"dockerfiles": dockerfiles}
