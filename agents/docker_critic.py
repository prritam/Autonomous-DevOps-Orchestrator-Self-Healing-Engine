from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage
import sys
import os
import re

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

llm = ChatOllama(model="llama2", temperature=0.1)

def docker_critic_node(state: AgentState):
    print("\n[7b. Docker Critic] Reviewing generated Dockerfiles...")
    services = state.get("services", [])
    dockerfiles = state.get("dockerfiles", {})
    feedbacks = state.get("docker_critic_feedbacks", {})
    
    for service in services:
        name = service["name"]
        info = service["info"].lower()
        dockerfile_content = dockerfiles.get(name, "").lower()
        
        # Skip if already valid
        if name in feedbacks and feedbacks[name] == "":
            continue
            
        print(f"--> Reviewing [{name}]...")
        original_dockerfile = dockerfiles.get(name, "")
        
        # 1. Deterministic Checks
        if "flask" in info and "uvicorn" in dockerfile_content:
            feedback = "You used 'uvicorn' in the CMD, but this is a Flask application. Use 'python app.py' or 'flask run'."
            print(f"    ❌ Rejected: {feedback}")
            feedbacks[name] = feedback
            continue
            
        if "uvicorn" in dockerfile_content and "fastapi" not in info:
            feedback = "You are trying to run uvicorn, but FastAPI is not in the dependencies."
            print(f"    ❌ Rejected: {feedback}")
            feedbacks[name] = feedback
            continue
        
        # 2. File-existence check: ensure all files used in RUN/pip/npm are COPYed
        service_path = None
        for s in services:
            if s["name"] == name:
                service_path = s["path"]
                break
        if service_path:
            actual_files = os.listdir(service_path)
            copied_files = re.findall(r'COPY\s+(\S+)', original_dockerfile)
            # Check if requirements.txt exists on disk but was not COPYed
            if "requirements.txt" in actual_files and not any("requirements" in c for c in copied_files):
                feedback = "You reference requirements.txt in pip install but forgot to COPY it. Add 'COPY requirements.txt .' before the RUN command."
                print(f"    ❌ Rejected (Missing COPY): {feedback}")
                feedbacks[name] = feedback
                continue
            if "package.json" in actual_files and not any("package" in c for c in copied_files):
                feedback = "You reference package.json in npm install but forgot to COPY it. Add 'COPY package.json .' before the RUN command."
                print(f"    ❌ Rejected (Missing COPY): {feedback}")
                feedbacks[name] = feedback
                continue
            
            # Check if Dockerfile uses 'npm run build' but package.json has no build script
            if "npm run build" in dockerfile_content and "package.json" in actual_files:
                import json
                try:
                    with open(os.path.join(service_path, "package.json"), "r") as pf:
                        pkg = json.load(pf)
                    scripts = pkg.get("scripts", {})
                    if "build" not in scripts:
                        feedback = "You added 'RUN npm run build' but the package.json has no 'build' script. Remove the build step. Just use 'CMD [\"node\", \"server.js\"]' to start the app."
                        print(f"    ❌ Rejected (No build script): {feedback}")
                        feedbacks[name] = feedback
                        continue
                except Exception:
                    pass
            
            # 3. Source file check: ensure every source file on disk is COPYed
            # (Catches: LLM copies package.json but forgets server.js or app.py)
            source_extensions = [".py", ".js", ".ts", ".go", ".rb"]
            for f in actual_files:
                _, ext = os.path.splitext(f)
                if ext in source_extensions:
                    # Check if this file (or a wildcard like COPY . .) is in the COPY commands
                    is_copied = any(f in c or c == "." or c == "./" for c in copied_files)
                    if not is_copied:
                        feedback = f"You forgot to COPY '{f}' into the container. Add 'COPY {f} .' to the Dockerfile."
                        print(f"    ❌ Rejected (Missing source file): {feedback}")
                        feedbacks[name] = feedback
                        break
            else:
                # Only continue to LLM check if the inner loop didn't break
                pass
            if feedbacks.get(name):
                continue
        # 2. LLM Checks
        prompt = f"""You are a strict DevOps Reviewer. Review the following Dockerfile against the project workspace information.
Check for obvious errors (e.g. using 'uvicorn' for a Flask app, or 'npm' for a Python app).

Workspace Info:
{service["info"]}

Dockerfile to review:
{dockerfiles.get(name, "")}

If the Dockerfile is perfectly valid for this workspace, reply with EXACTLY the word: VALID
If it has errors, explain what is wrong in 1-2 sentences. Do NOT rewrite the Dockerfile, just provide the feedback.
"""
        response = llm.invoke([HumanMessage(content=prompt)])
        feedback = response.content.strip()
        
        if feedback.upper().startswith("VALID"):
            print(f"    ✅ Approved: Dockerfile looks good!")
            feedbacks[name] = ""
        else:
            print(f"    ❌ Rejected: {feedback}")
            feedbacks[name] = feedback
            
    return {"docker_critic_feedbacks": feedbacks}
