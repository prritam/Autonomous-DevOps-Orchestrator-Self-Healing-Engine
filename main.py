import sys

# Fix Windows terminal encoding for emojis and special characters safely without closing streams
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from langgraph.graph import StateGraph, END
from state import AgentState

# Error Resolution Agents
from agents.log_analyzer import analyze_log_node
from agents.rag_researcher import research_node
from agents.fix_proposer import propose_fix_node
from agents.user_approval import user_approval_node
from agents.bash_executor import bash_executor_node

# CI/CD Agents
from agents.workspace_analyzer import workspace_analyzer_node
from agents.docker_architect import docker_architect_node
from agents.docker_critic import docker_critic_node
from agents.security_critic import security_critic_node
from agents.docker_tester import docker_tester_node
from agents.k8s_architect import k8s_architect_node
from agents.k8s_critic import k8s_critic_node
from agents.k8s_deployer import k8s_deployer_node
from agents.k8s_validator import k8s_validator_node

# --- Routers ---
def check_approval(state: AgentState):
    if state.get("user_approved"):
        return "execute"
    return "end"

def check_success(state: AgentState):
    if state.get("execution_success"):
        return "analyze_workspace"
    return "analyze_log"

def check_docker_critic(state: AgentState):
    feedbacks = state.get("docker_critic_feedbacks", {})
    if any(f != "" for f in feedbacks.values()):
        return "docker_architect"
    return "security_critic"

def check_security_critic(state: AgentState):
    feedbacks = state.get("docker_critic_feedbacks", {})
    if any(f != "" for f in feedbacks.values()):
        return "docker_architect"
    return "docker_tester"

def check_docker_status(state: AgentState):
    if state.get("docker_status") == "failed":
        return "analyze_log"
    return "k8s_architect"

def check_k8s_critic(state: AgentState):
    if state.get("k8s_critic_feedback"):
        return "k8s_architect"
    return "k8s_deployer"

def check_k8s_deploy_status(state: AgentState):
    if state.get("deployment_status") == "failed":
        return "analyze_log"
    return "k8s_validator"

def check_k8s_validate_status(state: AgentState):
    if state.get("deployment_status") == "failed":
        return "analyze_log"
    return "end"

def build_cicd_graph():
    workflow = StateGraph(AgentState)
    
    # CI/CD Nodes
    workflow.add_node("analyze_workspace", workspace_analyzer_node)
    workflow.add_node("docker_architect", docker_architect_node)
    workflow.add_node("docker_critic", docker_critic_node)
    workflow.add_node("security_critic", security_critic_node)
    workflow.add_node("docker_tester", docker_tester_node)
    workflow.add_node("k8s_architect", k8s_architect_node)
    workflow.add_node("k8s_critic", k8s_critic_node)
    workflow.add_node("k8s_deployer", k8s_deployer_node)
    workflow.add_node("k8s_validator", k8s_validator_node)
    
    # Self-Healing Nodes
    workflow.add_node("analyze_log", analyze_log_node)
    workflow.add_node("research", research_node)
    workflow.add_node("propose", propose_fix_node)
    workflow.add_node("approve", user_approval_node)
    workflow.add_node("execute", bash_executor_node)
    
    # --- Workflow Definition ---
    workflow.set_entry_point("analyze_workspace")
    
    workflow.add_edge("analyze_workspace", "docker_architect")
    workflow.add_edge("docker_architect", "docker_critic")
    
    workflow.add_conditional_edges(
        "docker_critic",
        check_docker_critic,
        {
            "docker_architect": "docker_architect",
            "security_critic": "security_critic"
        }
    )

    workflow.add_conditional_edges(
        "security_critic",
        check_security_critic,
        {
            "docker_architect": "docker_architect",
            "docker_tester": "docker_tester"
        }
    )
    
    workflow.add_conditional_edges(
        "docker_tester",
        check_docker_status,
        {
            "k8s_architect": "k8s_architect",
            "analyze_log": "analyze_log"
        }
    )
    
    workflow.add_edge("k8s_architect", "k8s_critic")
    
    workflow.add_conditional_edges(
        "k8s_critic",
        check_k8s_critic,
        {
            "k8s_architect": "k8s_architect",
            "k8s_deployer": "k8s_deployer"
        }
    )
    
    workflow.add_conditional_edges(
        "k8s_deployer",
        check_k8s_deploy_status,
        {
            "k8s_validator": "k8s_validator",
            "analyze_log": "analyze_log"
        }
    )
    
    workflow.add_conditional_edges(
        "k8s_validator",
        check_k8s_validate_status,
        {
            "end": END,
            "analyze_log": "analyze_log"
        }
    )
    
    # Self-healing loop edges
    workflow.add_edge("analyze_log", "research")
    workflow.add_edge("research", "propose")
    workflow.add_edge("propose", "approve")
    
    workflow.add_conditional_edges("approve", check_approval, {"execute": "execute", "end": END})
    workflow.add_conditional_edges("execute", check_success, {"analyze_workspace": "analyze_workspace", "analyze_log": "analyze_log"})
    
    return workflow.compile()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Autonomous DevOps Orchestrator & Self-Healing Agent")
    parser.add_argument("--cli", action="store_true", help="Run the terminal-based self-healing CLI loop instead of the dashboard")
    
    args = parser.parse_args()
    
    if args.cli:
        print("=== Starting Local DevOps Agent with LangGraph & Ollama (CLI Mode) ===")
        
        app_graph = build_cicd_graph()
        
        try:
            app_graph.invoke({
                "revision_count": 0,
                "services": [],
                "dockerfiles": {},
                "docker_critic_feedbacks": {},
                "docker_statuses": {}
            }, config={"recursion_limit": 30})
        except Exception as e:
            print(f"\nWorkflow interrupted: {e}")
            
        print("\n=== Workflow Complete ===")
    else:
        # Default: Start the gorgeous Interactive Web Dashboard
        print("=== Launching Interactive DevOps Orchestrator Dashboard ===")
        import uvicorn
        from web_server import app
        uvicorn.run(app, host="127.0.0.1", port=8000)
