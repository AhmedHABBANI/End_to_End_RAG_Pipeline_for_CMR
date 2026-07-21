const $ = selector => document.querySelector(selector);
const state = { busy: false };
const escapeHtml = value => String(value).replace(/[&<>'"]/g, character => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
})[character]);

async function loadDocuments() {
  const response = await fetch("/api/documents");
  const data = await response.json();
  $("#document-select").innerHTML = data.items.map(document =>
    `<option value="${escapeHtml(document.document_id)}">${escapeHtml(document.title)}</option>`
  ).join("");
  if (!data.items.length) throw new Error("Aucun rapport disponible");
}

function addUserMessage(question) {
  const article = document.createElement("article");
  article.className = "message user-message";
  const paragraph = document.createElement("p");
  paragraph.textContent = question;
  article.append(paragraph);
  $("#conversation").append(article);
}

function addAssistantMessage() {
  const fragment = $("#assistant-template").content.cloneNode(true);
  const article = fragment.querySelector("article");
  $("#conversation").append(fragment);
  return article;
}

function parseEvent(block) {
  const event = block.match(/^event: (.+)$/m)?.[1];
  const data = block.match(/^data: (.+)$/m)?.[1];
  return event && data ? { event, data: JSON.parse(data) } : null;
}

async function ask(question) {
  state.busy = true;
  $("#send-button").disabled = true;
  $("#welcome").hidden = true;
  addUserMessage(question);
  const message = addAssistantMessage();
  const progress = message.querySelector(".progress-line");
  const answer = message.querySelector(".answer");
  const citations = message.querySelector(".citations");
  const timing = message.querySelector(".timing");
  window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
  try {
    const response = await fetch("/api/chat/query", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, document_id: $("#document-select").value })
    });
    if (!response.ok || !response.body) throw new Error("Service indisponible");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop();
      for (const block of blocks) {
        const item = parseEvent(block);
        if (!item) continue;
        if (item.event === "progress") progress.querySelector("em").textContent = item.data.label;
        if (item.event === "result") renderResult(item.data, progress, answer, citations, timing);
        if (item.event === "error") throw new Error(item.data.message);
      }
      if (done) break;
    }
  } catch (error) {
    progress.hidden = true; answer.hidden = false; answer.textContent = error.message;
  } finally {
    state.busy = false; $("#send-button").disabled = false; $("#question").focus();
  }
}

function renderResult(result, progress, answer, citations, timing) {
  progress.hidden = true; answer.hidden = false; answer.textContent = result.answer;
  citations.innerHTML = (result.citations || []).map(citation => `
    <button class="citation" data-document="${escapeHtml(citation.document_id)}" data-page="${citation.page}" data-section="${escapeHtml(citation.section)}">
      <strong>Page ${citation.page}</strong><span>${escapeHtml(citation.section)}</span>
    </button>`).join("");
  citations.querySelectorAll(".citation").forEach(button => button.addEventListener("click", () => openSource(button.dataset)));
  const seconds = result.timings?.total_seconds;
  timing.textContent = seconds ? `Réponse contrôlée en ${seconds.toFixed(1)} s` : "";
}

function openSource(source) {
  $("#source-title").textContent = `Page ${source.page} · ${source.section}`;
  $("#source-image").src = `/api/documents/${source.document}/pages/${source.page}/image`;
  $("#source-dialog").showModal();
}

$("#chat-form").addEventListener("submit", event => {
  event.preventDefault(); if (state.busy) return;
  const question = $("#question").value.trim(); if (!question) return;
  $("#question").value = ""; ask(question);
});
$("#question").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); $("#chat-form").requestSubmit(); }
});
document.querySelectorAll("[data-question]").forEach(button => button.addEventListener("click", () => ask(button.dataset.question)));
$("#source-close").addEventListener("click", () => $("#source-dialog").close());
loadDocuments().catch(error => { $("#question").placeholder = error.message; $("#send-button").disabled = true; });
