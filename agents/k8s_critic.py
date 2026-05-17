from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

llm = ChatOllama(model="llama2", temperature=0.1)

def k8s_critic_node(state: AgentState):
    print("\n[9b. Kubernetes Critic] Reviewing the unified YAML manifests...")
    services = state.get("services", [])
    k8s_manifests = state.get("k8s_manifests", "")
    
    names = [s['name'] for s in services]
    
    prompt = f"""You are a strict Kubernetes Reviewer. Review the following YAML manifests.
CRITICAL CHECKS:
1. Does it contain BOTH a 'Deployment' AND a 'Service' for EACH of the following microservices: {names}? If any are missing, it is INVALID.
2. Are the container ports matching the service ports?

YAML to review:
{k8s_manifests}

If the YAML is perfectly valid and contains all required Deployments and Services, reply with EXACTLY the word: VALID
If it has errors or is missing anything, explain what is wrong in 1-2 sentences. Do NOT rewrite the YAML, just provide the feedback.
"""
    
    response = llm.invoke([HumanMessage(content=prompt)])
    feedback = response.content.strip()
    
    if feedback.upper().startswith("VALID"):
        print("--> Critic Approved: Kubernetes manifests look good!")
        return {"k8s_critic_feedback": ""}
    else:
        print(f"--> Critic Rejected: {feedback}")
        return {"k8s_critic_feedback": feedback}
