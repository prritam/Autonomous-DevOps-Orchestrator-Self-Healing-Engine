from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

# Use a common lightweight model in Ollama. Change model name if needed (e.g. 'llama3', 'qwen2', 'phi3').
llm = ChatOllama(model="llama2", temperature=0.1)

def analyze_log_node(state: AgentState):
    print("\n[1. Log Analyzer] Analyzing logs...")
    log_content = state.get("log_content", "")
    
    prompt = f"Analyze the following log/error and provide a concise 1-2 sentence summary of the core issue:\n\n{log_content}"
    response = llm.invoke([HumanMessage(content=prompt)])
    
    summary = response.content.strip()
    print(f"--> Summary: {summary}")
    
    return {"issue_summary": summary}
