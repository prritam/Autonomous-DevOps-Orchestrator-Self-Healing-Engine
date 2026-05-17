# 🌌 Autonomous DevOps Orchestrator & Self-Healing Engine

An advanced, agentic multi-agent DevOps pipeline that automates microservice containerization, Kubernetes orchestration, Helm package management, local cluster deployment, and real-time self-healing health validation using **LangGraph**, **FastAPI**, and the **Model Context Protocol (MCP)**.

---

## 🚀 Architectural Blueprint

```mermaid
flowchart TD
    A[Workspace Target] --> B[1. Workspace Analyzer]
    B --> C[2. Docker Architect]
    C --> D[3. Docker & DevSecOps Critics]
    D --> E[4. Kubernetes YAML Architect]
    E --> F[5. Kubernetes Manifest Critic]
    F --> G[6. Observability Probes Injector]
    G --> H[7. Helm Chart Packager]
    H --> I[8. Dual-Strategy Deployer: Kubectl or Helm]
    I -- Errors Caught --> J[9. AI Self-Healing Hub]
    J --> K[10. Log Analyzer Agent]
    K --> L[11. FastMCP Browser Search Server]
    L --> M[12. Fix Proposer Agent]
    M --> N[13. Bash Executor / Self-Healer]
    N -- Re-evaluate --> B
```

---

## ✨ Key Features

1. **Agentic Pipeline (LangGraph)**: Multi-agent flow utilizing specialized agents: Workspace Analyzer, Docker Architect, Security Critic, Kubernetes Architect, and Observability Proposer.
2. **AI Self-Healing Loop**: Captures exit codes/logs of failing container test runs or cluster deployment commands, isolation-analyzes the issue, and applies direct verified CLI recoveries.
3. **MCP Browser Search Server**: Built on FastMCP to safely launch context search clients, querying StackOverflow and GitHub issues, deep-scraping solutions to keep LLM context clean.
4. **DevSecOps Critics**: Container validations check Alpine base-image compliance, non-root user setups, secrets management, and port alignment matching.
5. **Modern Glassmorphic Dashboard**: A premium FastAPI served Single Page Application UI with path autocomplete suggestions, a dual-strategy deployment switcher, and glowing observability triggers.
6. **Integrated Observability**: Dynamic injection of readiness/liveness probes and automated background `kubectl port-forward` commands for Grafana & Prometheus dashboards.

---

## 🛠️ Installation & Setup

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
   cd localdevops
   ```

2. **Setup Virtual Environment & Install Dependencies**:
   ```bash
   python -m venv venv
   ./venv/Scripts/activate
   pip install -r requirements.txt
   ```

3. **Start the Web Dashboard**:
   ```bash
   python main.py
   ```

4. **Access the Platform**:
   Open **`http://localhost:8000`** in your browser!

---

## 🤝 Contributing
Contributions are welcome! Please feel free to open a Pull Request or issue to enhance our agentic pipeline.
