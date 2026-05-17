// Global Application State
let activeWorkspace = "";
let pipelineServices = [];
let pendingHealingCommand = "";

// Initialize App
document.addEventListener("DOMContentLoaded", () => {
    fetchVaultSecrets();
    pollState();
    // Start status polling loop every 3 seconds to keep console up to date
    setInterval(pollState, 3000);
});

// Helper: Format Console Logger Outputs
function logToConsole(message, type = "system") {
    const consoleBody = document.getElementById("console-logs");
    if (!consoleBody) return;
    
    const div = document.createElement("div");
    div.className = `log-line ${type}`;
    
    // Prefix based on log type
    let prefix = "$ ";
    if (type === "info") prefix = "ℹ️ ";
    else if (type === "success") prefix = "✅ ";
    else if (type === "error") prefix = "❌ ";
    else if (type === "agent") prefix = "🧠 [DevOps AI] ";
    
    div.innerText = `${prefix}${message}`;
    consoleBody.appendChild(div);
    consoleBody.scrollTop = consoleBody.scrollHeight;
}

function clearConsole() {
    const consoleBody = document.getElementById("console-logs");
    if (consoleBody) {
        consoleBody.innerHTML = '<div class="log-line system">$ Console cleared. Waiting for active logs...</div>';
    }
}

// Fetch general pipeline state (cache sync)
async function pollState() {
    try {
        const res = await fetch("/api/status");
        if (!res.ok) return;
        const state = await res.json();
        
        // Sync terminal logs from backend if new
        const consoleBody = document.getElementById("console-logs");
        const renderedCount = consoleBody.querySelectorAll(".log-line").length - 1; // skip clear line
        if (state.logs && state.logs.length > renderedCount) {
            for (let i = renderedCount; i < state.logs.length; i++) {
                const log = state.logs[i];
                let logType = "system";
                if (log.includes("✅")) logType = "success";
                else if (log.includes("❌") || log.includes("⚠️") || log.includes("🚨")) logType = "error";
                else if (log.includes("🧠") || log.includes("AI")) logType = "agent";
                else if (log.includes("🐳") || log.includes("☸️") || log.includes("📊")) logType = "info";
                
                logToConsole(log, logType);
            }
        }
        
        // Sync visual steps
        if (state.services && state.services.length > 0) {
            activeWorkspace = state.workspace_path;
            pipelineServices = state.services;
            renderDiscoveredServices(state.services);
            enableWorkflowNode("dockerize");
        }
        
        if (state.dockerfiles && Object.keys(state.dockerfiles).length > 0) {
            setNodeStatus("dockerize", "success");
            enableWorkflowNode("k8s");
        }
        
        if (state.k8s_manifests) {
            setNodeStatus("k8s", "success");
            enableWorkflowNode("helm");
        }
        
        if (state.helm_generated) {
            setNodeStatus("helm", "success");
            enableWorkflowNode("obs");
        }
        
        if (state.observability_generated) {
            setNodeStatus("obs", "success");
            document.getElementById("execution-panel").classList.remove("hidden");
        }
        
        // Sync Healing Panel if failed
        if (state.proposed_fix) {
            showHealingProposal(state.last_error, state.mcp_context, state.proposed_fix);
        } else {
            hideHealingProposal();
        }
    } catch (e) {
        console.error("Failed to sync pipeline state", e);
    }
}

// 1. Scan Workspace Target
async function triggerScan() {
    const pathInput = document.getElementById("project-path").value.trim();
    if (!pathInput) {
        logToConsole("Please specify a valid target directory path.", "error");
        return;
    }
    
    logToConsole(`Initiating filesystem workspace scan on: '${pathInput}'...`, "info");
    
    try {
        const res = await fetch("/api/scan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: pathInput })
        });
        
        const data = await res.json();
        if (res.ok) {
            activeWorkspace = pathInput;
            pipelineServices = data.services;
            renderDiscoveredServices(data.services);
            
            setNodeStatus("scan", "success");
            enableWorkflowNode("dockerize");
            document.getElementById("services-list").classList.remove("hidden");
        } else {
            logToConsole(data.detail || "Workspace directory scan failed.", "error");
        }
    } catch (e) {
        logToConsole(`Error executing target scan: ${e}`, "error");
    }
}

function renderDiscoveredServices(services) {
    const container = document.getElementById("services-list");
    container.innerHTML = "";
    
    services.forEach(svc => {
        const card = document.createElement("div");
        card.className = "service-card glass";
        
        const iconClass = svc.tech === "Python" ? "python" : "node";
        const iconHtml = svc.tech === "Python" 
            ? `<i class="fa-brands fa-python"></i>` 
            : `<i class="fa-brands fa-node-js"></i>`;
            
        card.innerHTML = `
            <div class="service-icon ${iconClass}">
                ${iconHtml}
            </div>
            <div class="service-details">
                <h4>${svc.name}</h4>
                <p>Tech Stack: <strong>${svc.tech}</strong> | Port: <strong>${svc.port}</strong></p>
            </div>
        `;
        container.appendChild(card);
    });
}

// 2. Dockerize Step
async function triggerDockerize() {
    if (isNodeDisabled("dockerize")) return;
    
    setNodeStatus("dockerize", "processing");
    logToConsole("Compiling container architecture & testing builds...", "info");
    
    try {
        const res = await fetch("/api/dockerize", { method: "POST" });
        const data = await res.json();
        
        if (res.ok && data.status === "success") {
            setNodeStatus("dockerize", "success");
            enableWorkflowNode("k8s");
        } else {
            setNodeStatus("dockerize", "disabled");
            logToConsole(`Docker build failure: ${data.error || "Generation error."}`, "error");
        }
    } catch (e) {
        setNodeStatus("dockerize", "disabled");
        logToConsole(`Dockerization step error: ${e}`, "error");
    }
}

// 3. Kubernetes Step
async function triggerK8s() {
    if (isNodeDisabled("k8s")) return;
    
    setNodeStatus("k8s", "processing");
    logToConsole("Generating unified Kubernetes manifests...", "info");
    
    try {
        const res = await fetch("/api/kubernetes", { method: "POST" });
        const data = await res.json();
        
        if (res.ok) {
            setNodeStatus("k8s", "success");
            enableWorkflowNode("helm");
        } else {
            setNodeStatus("k8s", "active");
            logToConsole(data.detail || "Kubernetes manifest compilation failed.", "error");
        }
    } catch (e) {
        setNodeStatus("k8s", "active");
        logToConsole(`Kubernetes compilation step error: ${e}`, "error");
    }
}

// 4. Helm Step
async function triggerHelm() {
    if (isNodeDisabled("helm")) return;
    
    setNodeStatus("helm", "processing");
    logToConsole("Compiling production Helm charts...", "info");
    
    try {
        const res = await fetch("/api/helm", { method: "POST" });
        const data = await res.json();
        
        if (res.ok) {
            setNodeStatus("helm", "success");
            enableWorkflowNode("obs");
        } else {
            setNodeStatus("helm", "active");
            logToConsole(data.detail || "Helm packaging failed.", "error");
        }
    } catch (e) {
        setNodeStatus("helm", "active");
        logToConsole(`Helm compiler error: ${e}`, "error");
    }
}

// 5. Observability Step
async function triggerObservability() {
    if (isNodeDisabled("obs")) return;
    
    setNodeStatus("obs", "processing");
    logToConsole("Generating health-checks & Grafana/Prometheus dashboard manifests...", "info");
    
    try {
        const res = await fetch("/api/observability", { method: "POST" });
        const data = await res.json();
        
        if (res.ok) {
            setNodeStatus("obs", "success");
            document.getElementById("execution-panel").classList.remove("hidden");
        } else {
            setNodeStatus("obs", "active");
            logToConsole(data.detail || "Observability generation failed.", "error");
        }
    } catch (e) {
        setNodeStatus("obs", "active");
        logToConsole(`Observability compiler error: ${e}`, "error");
    }
}

let deployStrategy = 'k8s';

function setDeployMode(mode) {
    deployStrategy = mode;
    logToConsole(`Updated Deployment strategy choice to: [${mode.toUpperCase()}]`, "info");
    
    const k8sBtn = document.getElementById("btn-mode-k8s");
    const helmBtn = document.getElementById("btn-mode-helm");
    
    if (mode === "k8s") {
        k8sBtn.classList.add("active");
        helmBtn.classList.remove("active");
    } else {
        helmBtn.classList.add("active");
        k8sBtn.classList.remove("active");
    }
}

// 6. Deploy manifest to Kind Cluster
async function triggerDeploy() {
    logToConsole(`Deploying configurations to target cluster via [${deployStrategy.toUpperCase()}]...`, "info");
    document.getElementById("btn-deploy").disabled = true;
    
    try {
        const res = await fetch("/api/deploy", { 
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode: deployStrategy })
        });
        const data = await res.json();
        
        if (res.ok && data.status === "success") {
            logToConsole(`Microservices stack applied inside default namespace successfully using ${deployStrategy.toUpperCase()}!`, "success");
            
            // Show the direct observability links
            const obsLinks = document.getElementById("observability-links");
            if (obsLinks) {
                obsLinks.classList.remove("hidden");
            }
        } else {
            logToConsole(`Deployment failed: ${data.error || "Generation error."}`, "error");
            if (data.proposed_fix) {
                logToConsole("AI Self-Healing loop triggered for deployment failure...", "error");
                showHealingProposal(data.error, data.research, data.proposed_fix);
            }
        }
    } catch (e) {
        logToConsole(`Deploy CLI execution error: ${e}`, "error");
    } finally {
        document.getElementById("btn-deploy").disabled = false;
    }
}

// 7. Validate Health and Trigger Self-Healing
async function triggerValidate() {
    logToConsole("Checking deployment health parameters...", "info");
    document.getElementById("btn-validate").disabled = true;
    
    try {
        const res = await fetch("/api/validate", { method: "POST" });
        const data = await res.json();
        
        if (res.ok && data.status === "success") {
            logToConsole("Cluster check success! ALL services running successfully.", "success");
        } else {
            logToConsole(`Cluster validation failed! AI Self-Healing loop triggered...`, "error");
            showHealingProposal(data.issue, data.research, data.proposed_fix);
        }
    } catch (e) {
        logToConsole(`Health validation execution error: ${e}`, "error");
    } finally {
        document.getElementById("btn-validate").disabled = false;
    }
}

// 8. Self-Healing Approval
async function approveHealing() {
    if (!pendingHealingCommand) return;
    
    logToConsole(`Sending User Approval to execute command: '${pendingHealingCommand}'`, "info");
    
    try {
        const res = await fetch("/api/heal/approve", { method: "POST" });
        const data = await res.json();
        
        if (res.ok) {
            logToConsole("AI Self-Healing fix successfully executed! Retrying validation...", "success");
            hideHealingProposal();
            
            // Automatically re-verify deployment
            setTimeout(triggerValidate, 2000);
        } else {
            logToConsole(`Self-healing fix failed: ${data.detail}`, "error");
        }
    } catch (e) {
        logToConsole(`Execution error on self-healing fix: ${e}`, "error");
    }
}

function showHealingProposal(error, research, proposal) {
    pendingHealingCommand = proposal;
    
    document.getElementById("healing-error").innerText = error || "Container crash loop detected.";
    document.getElementById("healing-research").innerText = research || "No search results compiled.";
    document.getElementById("healing-proposal").innerText = proposal || "No command generated.";
    
    document.getElementById("healing-idle-view").classList.add("hidden");
    document.getElementById("healing-active-view").classList.remove("hidden");
    document.getElementById("healing-alert-badge").classList.remove("hidden");
}

function hideHealingProposal() {
    pendingHealingCommand = "";
    document.getElementById("healing-idle-view").classList.remove("hidden");
    document.getElementById("healing-active-view").classList.add("hidden");
    document.getElementById("healing-alert-badge").classList.add("hidden");
}

function resetHealing() {
    hideHealingProposal();
    logToConsole("AI self-healing proposal ignored by user.", "system");
}

// --- Workflow Navigation Utilities ---
function enableWorkflowNode(nodeId) {
    const node = document.getElementById(`node-${nodeId}`);
    if (node) {
        node.classList.remove("disabled");
        if (!node.classList.contains("success")) {
            node.classList.add("active");
        }
    }
}

function setNodeStatus(nodeId, status) {
    const node = document.getElementById(`node-${nodeId}`);
    if (!node) return;
    
    node.className = "workflow-node"; // reset classes
    
    if (status === "active") {
        node.classList.add("active");
    } else if (status === "success") {
        node.classList.add("success");
    } else if (status === "processing") {
        node.classList.add("processing");
    } else if (status === "disabled") {
        node.classList.add("disabled");
    }
}

function isNodeDisabled(nodeId) {
    const node = document.getElementById(`node-${nodeId}`);
    return node ? node.classList.contains("disabled") : true;
}

// --- SECRETS VAULT MANAGEMENT ---
function openVaultModal() {
    document.getElementById("vault-modal").classList.remove("hidden");
}

function closeVaultModal() {
    document.getElementById("vault-modal").classList.add("hidden");
}

async function fetchVaultSecrets() {
    try {
        const res = await fetch("/api/vault/get");
        const secrets = await res.json();
        
        const container = document.getElementById("vault-keys-container");
        container.innerHTML = "";
        
        const keys = Object.keys(secrets);
        if (keys.length === 0) {
            // Add a default blank row
            addVaultKeyRow("", "");
        } else {
            keys.forEach(k => {
                addVaultKeyRow(k, secrets[k]);
            });
        }
    } catch (e) {
        console.error("Failed to fetch vault secrets", e);
    }
}

function addVaultKey() {
    addVaultKeyRow("", "");
}

function addVaultKeyRow(key, value) {
    const container = document.getElementById("vault-keys-container");
    const div = document.createElement("div");
    div.className = "secret-pair";
    div.innerHTML = `
        <input type="text" placeholder="SECRET_KEY" value="${key}" class="vault-key-input">
        <input type="password" placeholder="•••••••••••••••" value="${value}" class="vault-value-input">
        <button class="btn btn-icon-only" onclick="this.parentElement.remove()"><i class="fa-solid fa-trash-can"></i></button>
    `;
    container.appendChild(div);
}

async function saveVaultSecrets() {
    const keys = document.querySelectorAll(".vault-key-input");
    const values = document.querySelectorAll(".vault-value-input");
    
    const secrets = {};
    for (let i = 0; i < keys.length; i++) {
        const k = keys[i].value.trim();
        const v = values[i].value.trim();
        if (k && v) {
            secrets[k] = v;
        }
    }
    
    try {
        const res = await fetch("/api/vault/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ secrets })
        });
        
        if (res.ok) {
            logToConsole("Secrets Vault configured successfully! Credentials protected.", "success");
            closeVaultModal();
        } else {
            logToConsole("Failed to save credentials into Vault storage.", "error");
        }
    } catch (e) {
        logToConsole(`Vault save execution error: ${e}`, "error");
    }
}

// --- DIRECTORY AUTOCOMPLETE / SEARCH SUGGESTIONS ---
let suggestTimeout = null;

async function showDirSuggestions(val) {
    const box = document.getElementById("dir-suggestions");
    if (!val || val.trim().length === 0) {
        box.classList.add("hidden");
        box.innerHTML = "";
        return;
    }
    
    // Throttle typing events
    clearTimeout(suggestTimeout);
    suggestTimeout = setTimeout(async () => {
        try {
            const res = await fetch(`/api/dir/suggest?query=${encodeURIComponent(val)}`);
            const data = await res.json();
            
            if (data.status === "success" && data.matches && data.matches.length > 0) {
                box.innerHTML = "";
                box.classList.remove("hidden");
                
                data.matches.forEach(match => {
                    const item = document.createElement("div");
                    item.className = "dir-suggestion-item";
                    item.innerHTML = `<i class="fa-solid fa-folder"></i> <span>${match}</span>`;
                    item.onclick = () => {
                        document.getElementById("project-path").value = match;
                        box.classList.add("hidden");
                        box.innerHTML = "";
                        logToConsole(`Selected target workspace folder: ${match}`, "info");
                    };
                    box.appendChild(item);
                });
            } else {
                box.classList.add("hidden");
            }
        } catch (e) {
            console.error("Suggestions fetch error:", e);
        }
    }, 150);
}

// Close suggestions on outside clicks
document.addEventListener("click", (e) => {
    const box = document.getElementById("dir-suggestions");
    const input = document.getElementById("project-path");
    if (box && e.target !== input && !box.contains(e.target)) {
        box.classList.add("hidden");
    }
});
