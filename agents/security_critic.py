from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

llm = ChatOllama(model="llama2", temperature=0.1)

def security_critic_node(state: AgentState):
    print("\n[7c. DevSecOps Scanner] Analyzing Dockerfiles for security vulnerabilities...")
    services = state.get("services", [])
    dockerfiles = state.get("dockerfiles", {})
    feedbacks = state.get("docker_critic_feedbacks", {})
    
    for service in services:
        name = service["name"]
        
        # Only check security if the regular critic approved it (or if it hasn't been checked yet, though it should have)
        if feedbacks.get(name) != "":
            continue
            
        print(f"--> Scanning [{name}] for vulnerabilities...")
        
        prompt = f"""You are a strict DevSecOps Security Engineer. Review this Dockerfile for security best practices.
Specifically look for:
1. Is it running as root? (It should create and switch to a non-root USER).
2. Is it using a highly vulnerable base image? (It should use -slim or -alpine).

Dockerfile to review:
{dockerfiles.get(name, "")}

If the Dockerfile is perfectly secure (runs as non-root user and uses a slim/alpine image), reply with EXACTLY the word: SECURE
If it is insecure, explain the security flaw in 1-2 sentences. Do NOT rewrite it, just provide the feedback.
"""
        response = llm.invoke([HumanMessage(content=prompt)])
        feedback = response.content.strip()
        
        if feedback.upper().startswith("SECURE"):
            print("    ✅ Security Approved")
            feedbacks[name] = ""
        else:
            print(f"    ❌ Security Rejected: {feedback}")
            feedbacks[name] = f"SECURITY VIOLATION: {feedback}"
            
    return {"docker_critic_feedbacks": feedbacks}
