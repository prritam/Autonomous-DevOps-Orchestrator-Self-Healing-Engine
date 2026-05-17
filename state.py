from typing import TypedDict, Optional, List, Dict

class ServiceInfo(TypedDict):
    name: str
    path: str
    tech: str
    info: str

class AgentState(TypedDict):
    # Original Error resolving states
    log_content: str
    issue_summary: str
    research_context: str
    proposed_fix: str
    user_approved: bool
    execution_success: bool
    execution_output: str
    revision_count: int
    
    # --- Microservices Pipeline States ---
    services: List[ServiceInfo]
    
    # Store artifacts per service (key = service name)
    dockerfiles: Dict[str, str]
    docker_critic_feedbacks: Dict[str, str]
    docker_statuses: Dict[str, str]
    docker_status: str  # Overall pass/fail gate for routing
    
    # Unified Kubernetes Orchestration
    k8s_manifests: str
    k8s_critic_feedback: str
    deployment_status: str
