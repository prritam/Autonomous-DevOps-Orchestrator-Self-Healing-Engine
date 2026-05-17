from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

llm = ChatOllama(model="llama2", temperature=0.1)

def propose_fix_node(state: AgentState):
    print("\n[3. Fix Proposer] Generating fix...")
    issue = state.get("issue_summary", "")
    context = state.get("research_context", "")
    log_content = state.get("log_content", "")
    
    # --- Deterministic Pattern Matching (CI/CD-aware) ---
    # These catch common K8s/Docker errors that llama2 can't reason about
    
    issue_lower = issue.lower() + " " + log_content.lower()
    
    # Pattern 1: Image not found / ImagePullBackOff
    if "imagepullbackoff" in issue_lower or "errimagepull" in issue_lower:
        proposed_fix = "kubectl delete deployment --all && python cicd_main.py"
        print(f"--> Deterministic Fix (ImagePull): Re-run the pipeline to rebuild images.")
        return {"proposed_fix": proposed_fix}
    
    # Pattern 2: CrashLoopBackOff (generic container crash)
    if "crashloopbackoff" in issue_lower:
        proposed_fix = "kubectl delete deployment --all && python cicd_main.py"
        print(f"--> Deterministic Fix (CrashLoop): Clean slate re-deploy.")
        return {"proposed_fix": proposed_fix}
    
    # Pattern 3: Module not found (Node.js / Python import error)
    if "cannot find module" in issue_lower or "modulenotfounderror" in issue_lower:
        proposed_fix = "kubectl delete deployment --all && python cicd_main.py"
        print(f"--> Deterministic Fix (Missing Module): Source file not copied. Re-run pipeline.")
        return {"proposed_fix": proposed_fix}
    
    # Pattern 4: Docker build failure
    if "docker build failed" in issue_lower:
        proposed_fix = "python cicd_main.py"
        print(f"--> Deterministic Fix (Docker Build): Re-run pipeline with corrected Dockerfile.")
        return {"proposed_fix": proposed_fix}
    
    # --- Fallback: LLM-based fix (for unknown errors) ---
    prompt = f"""You are a DevOps expert running on WINDOWS with PowerShell.
Based on the issue and research context, propose a SINGLE valid PowerShell command to fix the issue.
IMPORTANT RULES:
- Do NOT use Linux commands (sudo, apt, sed, grep, awk).
- Do NOT use made-up commands like 'kubectl reset-pod' or 'Get-AzKubernetesPod'.
- Only use real commands: kubectl, docker, python, pip, npm.
- Only output the raw command. No explanations. No markdown.

Issue: {issue}
Research Context: {context}"""    

    response = llm.invoke([HumanMessage(content=prompt)])
    proposed_fix = response.content.strip()
    
    # Clean up markdown if the LLM hallucinated it
    if proposed_fix.startswith("```bash"): proposed_fix = proposed_fix[7:]
    elif proposed_fix.startswith("```powershell"): proposed_fix = proposed_fix[13:]
    elif proposed_fix.startswith("```sh"): proposed_fix = proposed_fix[5:]
    if proposed_fix.startswith("```"): proposed_fix = proposed_fix[3:]
    if proposed_fix.endswith("```"): proposed_fix = proposed_fix[:-3]
        
    proposed_fix = proposed_fix.strip()
    
    return {"proposed_fix": proposed_fix}
