const ui = {
  fileInput: document.getElementById("fileInput"),
  dropZone: document.getElementById("dropZone"),
  fileCard: document.getElementById("fileCard"),
  fileName: document.getElementById("fileName"),
  fileStatus: document.getElementById("fileStatus"),
  replaceFile: document.getElementById("replaceFile"),
  modelInput: document.getElementById("modelInput"),
  effortSelect: document.getElementById("effortSelect"),
  timeoutInput: document.getElementById("timeoutInput"),
  newSessionButton: document.getElementById("newSessionButton"),
  connectionDot: document.getElementById("connectionDot"),
  connectionText: document.getElementById("connectionText"),
  stateBadge: document.getElementById("stateBadge"),
  headerFileName: document.getElementById("headerFileName"),
  messages: document.getElementById("messages"),
  quickActions: document.getElementById("quickActions"),
  messageInput: document.getElementById("messageInput"),
  sendButton: document.getElementById("sendButton"),
  runIndicator: document.getElementById("runIndicator"),
  flowCount: document.getElementById("flowCount"),
  operationCount: document.getElementById("operationCount"),
  evidenceCount: document.getElementById("evidenceCount"),
  reviewCount: document.getElementById("reviewCount"),
  passportState: document.getElementById("passportState"),
  archetypeValue: document.getElementById("archetypeValue"),
  wasteValue: document.getElementById("wasteValue"),
  productValue: document.getElementById("productValue"),
  functionalUnitValue: document.getElementById("functionalUnitValue"),
  graphLabel: document.getElementById("graphLabel"),
  processGraph: document.getElementById("processGraph"),
  artifactLabel: document.getElementById("artifactLabel"),
  artifactList: document.getElementById("artifactList"),
  toast: document.getElementById("toast"),
};

let session = null;
let pollTimer = null;
let renderedSignature = "";

const stateLabels = {
  waiting_for_file: "等待文件",
  ready: "准备分析",
  running: "运行中",
  completed: "已完成",
  needs_review: "需要复核",
  abstained: "已停止",
  failed: "失败",
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

function currentConfig() {
  return {
    model: ui.modelInput.value.trim() || "gpt-5.6-sol",
    reasoning_effort: ui.effortSelect.value,
    model_timeout: Number(ui.timeoutInput.value || 360),
    max_retries: 2,
  };
}

async function createSession() {
  stopPolling();
  renderedSignature = "";
  session = await api("/api/session", {
    method: "POST",
    body: JSON.stringify(currentConfig()),
  });
  ui.connectionDot.classList.add("online");
  ui.connectionText.textContent = "本地服务已连接";
  render(session);
}

async function uploadFile(file) {
  if (!session) return;
  if (!file) return;
  ui.fileCard.classList.remove("hidden");
  ui.dropZone.classList.add("hidden");
  ui.fileName.textContent = file.name;
  ui.fileStatus.textContent = "正在读取文件…";
  try {
    const contentBase64 = await fileToBase64(file);
    session = await api("/api/upload", {
      method: "POST",
      body: JSON.stringify({
        session_id: session.session_id,
        filename: file.name,
        content_base64: contentBase64,
      }),
    });
    showToast("论文已上传");
    render(session);
    ui.messageInput.value = "开始分析";
    resizeComposer();
  } catch (error) {
    showToast(error.message, true);
    ui.fileStatus.textContent = "上传失败";
  }
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

async function sendMessage(prompt = null) {
  if (!session || session.state === "running") return;
  const message = (prompt ?? ui.messageInput.value).trim();
  if (!message) return;
  ui.messageInput.value = "";
  resizeComposer();
  try {
    session = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        session_id: session.session_id,
        message,
        ...currentConfig(),
      }),
    });
    render(session);
    if (session.state === "running") startPolling();
  } catch (error) {
    showToast(error.message, true);
  }
}

function startPolling() {
  stopPolling();
  pollTimer = window.setInterval(refreshSession, 1800);
}

function stopPolling() {
  if (pollTimer) window.clearInterval(pollTimer);
  pollTimer = null;
}

async function refreshSession() {
  if (!session) return;
  try {
    session = await api(`/api/session?session_id=${encodeURIComponent(session.session_id)}`);
    render(session);
    if (session.state !== "running") stopPolling();
  } catch (error) {
    stopPolling();
    ui.connectionDot.classList.remove("online");
    ui.connectionText.textContent = "连接中断";
    showToast(error.message, true);
  }
}

function render(state) {
  const signature = JSON.stringify({
    state: state.state,
    updated: state.updated_at,
    messages: state.messages.map((item) => [item.message_id, item.status, item.updated_at]),
  });

  ui.stateBadge.className = `state-badge ${state.state}`;
  ui.stateBadge.textContent = stateLabels[state.state] || state.state;
  ui.headerFileName.textContent = state.input_name || "尚未上传";
  ui.sendButton.disabled = state.state === "running";
  ui.messageInput.disabled = state.state === "running";
  ui.runIndicator.classList.toggle("live", state.state === "running");
  ui.runIndicator.textContent = state.state === "running" ? "RUNNING" : "IDLE";

  if (state.input_name) {
    ui.fileCard.classList.remove("hidden");
    ui.dropZone.classList.add("hidden");
    ui.fileName.textContent = state.input_name;
    ui.fileStatus.textContent = state.state === "running" ? "Agent 正在处理" : "文件已就绪";
  } else {
    ui.fileCard.classList.add("hidden");
    ui.dropZone.classList.remove("hidden");
  }

  ui.quickActions.classList.toggle("hidden", !state.summary || state.state === "running");
  renderSummary(state.summary);
  if (signature !== renderedSignature) {
    renderMessages(state.messages);
    renderedSignature = signature;
  }
}

function renderMessages(messages) {
  ui.messages.replaceChildren();
  for (const message of messages) {
    const row = document.createElement("article");
    row.className = `message ${message.role} ${message.status === "working" ? "working" : ""}`;

    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    avatar.textContent = message.role === "user" ? "YOU" : "LCI";

    const body = document.createElement("div");
    body.className = "message-body";

    const role = document.createElement("p");
    role.className = "message-role";
    role.textContent = message.role === "user" ? "USER" : "AGENT";

    const content = document.createElement("div");
    content.className = "message-content";
    content.textContent = message.content;

    body.append(role, content);
    if (message.citations?.length) {
      const citations = document.createElement("div");
      citations.className = "citation-list";
      for (const citation of message.citations) {
        const chip = document.createElement("span");
        chip.className = `citation-chip ${citation.verified === false ? "unverified" : ""}`;
        chip.textContent = `P.${citation.page ?? "?"} · ${citation.locator || "source"}`;
        chip.title = citation.quote || "";
        citations.append(chip);
      }
      body.append(citations);
    }
    row.append(avatar, body);
    ui.messages.append(row);
  }
  window.requestAnimationFrame(() => {
    ui.messages.scrollTop = ui.messages.scrollHeight;
  });
}

function renderSummary(summary) {
  if (!summary) {
    for (const element of [ui.flowCount, ui.operationCount, ui.evidenceCount, ui.reviewCount]) {
      element.textContent = "—";
    }
    ui.passportState.textContent = "尚未生成";
    ui.archetypeValue.textContent = "—";
    ui.wasteValue.textContent = "—";
    ui.productValue.textContent = "—";
    ui.functionalUnitValue.textContent = "—";
    ui.graphLabel.textContent = "等待分析";
    ui.processGraph.className = "process-graph empty-state";
    ui.processGraph.innerHTML = '<div class="empty-orbit"></div><p>分析完成后显示工艺节点</p>';
    ui.artifactLabel.textContent = "0 files";
    ui.artifactList.innerHTML = '<p class="muted">尚无产物</p>';
    return;
  }

  ui.flowCount.textContent = summary.inventory_count ?? summary.flow_count;
  ui.operationCount.textContent = summary.operations.length;
  ui.evidenceCount.textContent = `${summary.evidence.verified}/${summary.evidence.total}`;
  ui.reviewCount.textContent = summary.review_items.length;
  ui.passportState.textContent = summary.artifacts.some((item) => item.name === "passport.json") ? "已生成" : "未生成";
  ui.archetypeValue.textContent = summary.archetype || "—";
  ui.wasteValue.textContent = summary.waste_names?.join("、") || "—";
  ui.productValue.textContent = summary.target_product || "—";
  ui.functionalUnitValue.textContent = summary.functional_unit || "—";
  renderProcessGraph(summary.operations, summary.variant_count || 0);
  renderArtifacts(summary.artifacts);
}

function renderProcessGraph(operations, variantCount = 0) {
  ui.graphLabel.textContent = variantCount
    ? `${operations.length} nodes · ${variantCount} variants`
    : `${operations.length} nodes`;
  ui.processGraph.replaceChildren();
  ui.processGraph.className = "process-graph";
  if (!operations.length) {
    ui.processGraph.className = "process-graph empty-state";
    ui.processGraph.innerHTML = '<div class="empty-orbit"></div><p>未形成操作节点</p>';
    return;
  }
  operations.forEach((operation, index) => {
    const node = document.createElement("div");
    node.className = "operation-node";
    const number = document.createElement("span");
    number.className = "node-index";
    number.textContent = String(index + 1).padStart(2, "0");
    const name = document.createElement("span");
    name.className = "node-name";
    name.textContent = operation.name;
    const type = document.createElement("span");
    type.className = "node-type";
    type.textContent = operation.operation_type;
    node.append(number, name, type);
    ui.processGraph.append(node);
  });
}

function renderArtifacts(artifacts) {
  ui.artifactLabel.textContent = `${artifacts.length} files`;
  ui.artifactList.replaceChildren();
  if (!artifacts.length) {
    ui.artifactList.innerHTML = '<p class="muted">尚无产物</p>';
    return;
  }
  for (const artifact of artifacts) {
    const link = document.createElement("a");
    link.className = "artifact-item";
    link.href = `/api/artifact?session_id=${encodeURIComponent(session.session_id)}&name=${encodeURIComponent(artifact.name)}`;
    link.innerHTML = `<span class="artifact-name">${escapeHtml(artifact.name)}</span><span class="artifact-size">${formatBytes(artifact.bytes)} ↓</span>`;
    ui.artifactList.append(link);
  }
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function showToast(message, error = false) {
  ui.toast.textContent = message;
  ui.toast.className = `toast visible ${error ? "error" : ""}`;
  window.setTimeout(() => {
    ui.toast.className = "toast";
  }, 2800);
}

function resizeComposer() {
  ui.messageInput.style.height = "auto";
  ui.messageInput.style.height = `${Math.min(ui.messageInput.scrollHeight, 130)}px`;
}

ui.fileInput.addEventListener("change", (event) => uploadFile(event.target.files[0]));
ui.replaceFile.addEventListener("click", () => ui.fileInput.click());
ui.dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  ui.dropZone.classList.add("dragging");
});
ui.dropZone.addEventListener("dragleave", () => ui.dropZone.classList.remove("dragging"));
ui.dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  ui.dropZone.classList.remove("dragging");
  uploadFile(event.dataTransfer.files[0]);
});
ui.sendButton.addEventListener("click", () => sendMessage());
ui.messageInput.addEventListener("input", resizeComposer);
ui.messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMessage();
  }
});
ui.quickActions.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-prompt]");
  if (button) sendMessage(button.dataset.prompt);
});
ui.newSessionButton.addEventListener("click", async () => {
  if (session?.state === "running" && !window.confirm("当前任务正在运行，仍要新建会话吗？")) return;
  await createSession();
  showToast("已新建会话");
});

createSession().catch((error) => {
  ui.connectionText.textContent = "无法连接本地服务";
  showToast(error.message, true);
});
