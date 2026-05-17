import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

def user_approval_node(state: AgentState):
    proposed_fix = state.get("proposed_fix", "")
    print(f"\n[4. User Approval]")
    print(f"Proposed Fix:\n\n  {proposed_fix}\n")
    
    while True:
        choice = input("Execute this fix? [Y/n]: ").strip().lower()
        if choice in ['y', 'yes', '']:
            return {"user_approved": True}
        elif choice in ['n', 'no']:
            return {"user_approved": False}
        else:
            print("Please enter Y or n.")
