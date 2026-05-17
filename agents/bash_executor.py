import subprocess
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

def bash_executor_node(state: AgentState):
    proposed_fix = state.get("proposed_fix", "")
    print(f"\n[5. Bash Executor] Executing command: {proposed_fix}")
    
    try:
        # On Windows, force PowerShell to run the command, and fix utf-8 decode errors
        if os.name == 'nt':
            cmd_to_run = ["powershell", "-Command", proposed_fix]
            use_shell = False
        else:
            cmd_to_run = proposed_fix
            use_shell = True
            
        result = subprocess.run(
            cmd_to_run,
            shell=use_shell,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8"
        )
        print("--> Success! Output:")
        print(result.stdout)
        return {
            "execution_success": True, 
            "execution_output": result.stdout,
            "log_content": "Fixed successfully!" # Clear error state
        }
    except subprocess.CalledProcessError as e:
        print(f"--> Failed! Error:\n{e.stderr}")
        new_log = f"Attempted fix: '{proposed_fix}'\nBut it failed with error:\n{e.stderr}"
        return {
            "execution_success": False, 
            "execution_output": e.stderr,
            "log_content": new_log # Feed error back to the start
        }
