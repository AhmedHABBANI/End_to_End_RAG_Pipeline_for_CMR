const state = { documentId: null, offset: 0, limit: 12, total: 0 };
const $ = (selector) => document.querySelector(selector);

async function api(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`API ${response.status}`);
  return response.json();
}

async function post(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { method: "POST", ...options });
  } catch (error) {
    throw new Error("Connexion au serveur interrompue. Redémarrez le serveur administrateur puis réessayez.");
  }
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `API ${response.status}`);
  return payload;
}

function metric(value, label) {
  return `<article class="metric"><strong>${value ?? 0}</strong><span>${label}</span></article>`;
}

async function loadOverview() {
  await api("/api/admin/health");
  $(".health").classList.add("online");
  $("#health-label").textContent = "API disponible";
  const documents = await api("/api/admin/documents");
  if (!documents.items.length) throw new Error("Aucun rapport normalisé");
  const document = documents.items[0];
  state.documentId = document.document_id;
  $("#document-title").textContent = document.title;
  $("#document-meta").textContent = `${document.institution} · Exercice ${document.report_year}`;
  $("#document-status").textContent = document.status.replaceAll("_", " ");
  const routes = document.route_counts;
  $("#metrics").innerHTML = [
    metric(document.page_count, "Pages"), metric(document.chunk_count, "Chunks"),
    metric(routes.text, "Textuelles"), metric(routes.multimodal, "Multimodales"),
    metric(routes.section_divider, "Séparateurs"),
    metric((routes.skip_frontmatter || 0) + (routes.skip_blank || 0), "Ignorées")
  ].join("");
  await Promise.all([loadJobs(), loadPages()]);
}

async function loadJobs() {
  const data = await api("/api/admin/jobs");
  $("#jobs").innerHTML = data.items.map(job => `
    <article class="job">
      <strong>${job.step.replaceAll("_", " ")}</strong>
      <p>${job.details}</p><p class="muted">${job.status}</p>
      <div class="progress"><span style="width:${job.progress * 100}%"></span></div>
      ${job.error ? `<p class="muted">${job.error}</p><button data-retry="${job.job_id}">Relancer</button>` : ""}
    </article>`).join("");
  document.querySelectorAll("[data-retry]").forEach(button => button.addEventListener("click", async () => {
    button.disabled = true;
    await post(`/api/admin/jobs/${button.dataset.retry}/retry`);
    scheduleJobRefresh();
  }));
}

function scheduleJobRefresh() {
  window.clearTimeout(state.jobTimer);
  state.jobTimer = window.setTimeout(async () => {
    const jobs = await api("/api/admin/jobs");
    await loadJobs();
    if (jobs.items.some(job => ["queued", "running"].includes(job.status))) {
      scheduleJobRefresh();
    } else {
      window.location.reload();
    }
  }, 2500);
}

async function loadPages() {
  const params = new URLSearchParams({ offset: state.offset, limit: state.limit });
  const route = $("#route-filter").value;
  const query = $("#search-filter").value.trim();
  if (route) params.set("route", route);
  if (query) params.set("q", query);
  const data = await api(`/api/admin/documents/${state.documentId}/pages?${params}`);
  state.total = data.total;
  $("#pages-count").textContent = `${data.total} page${data.total > 1 ? "s" : ""}`;
  $("#pages").innerHTML = data.items.map(page => `
    <article class="page-card" tabindex="0" data-page="${page.page_number}">
      <img src="${page.image_url}" loading="lazy" alt="Page ${page.page_number}">
      <div class="page-card-body"><span class="route">${page.route}</span>
      <span class="page-number">p. ${page.page_number}</span>
      <h3>${page.title || page.section || "Sans titre"}</h3></div>
    </article>`).join("") || "<p class='muted'>Aucune page ne correspond aux filtres.</p>";
  const start = data.total ? state.offset + 1 : 0;
  $("#page-position").textContent = `${start}–${Math.min(state.offset + state.limit, data.total)} / ${data.total}`;
  $("#previous").disabled = state.offset === 0;
  $("#next").disabled = state.offset + state.limit >= data.total;
  document.querySelectorAll(".page-card").forEach(card => {
    card.addEventListener("click", () => openPage(card.dataset.page));
    card.addEventListener("keydown", event => { if (event.key === "Enter") openPage(card.dataset.page); });
  });
}

async function openPage(pageNumber) {
  const page = await api(`/api/admin/documents/${state.documentId}/pages/${pageNumber}`);
  $("#dialog-image").src = page.image_url;
  $("#dialog-route").textContent = `${page.route} · page ${page.page_number}`;
  $("#dialog-title").textContent = page.title || page.section || "Sans titre";
  $("#dialog-reasons").textContent = page.classification_reasons.join(" · ");
  $("#dialog-text").textContent = page.clean_text || "Aucun texte extrait.";
  $("#page-dialog").showModal();
}

$("#filters").addEventListener("submit", event => { event.preventDefault(); state.offset = 0; loadPages(); });
$("#previous").addEventListener("click", () => { state.offset = Math.max(0, state.offset - state.limit); loadPages(); });
$("#next").addEventListener("click", () => { state.offset += state.limit; loadPages(); });
$("#dialog-close").addEventListener("click", () => $("#page-dialog").close());
$("#upload-form").addEventListener("submit", async event => {
  event.preventDefault();
  const file = $("#pdf-file").files[0];
  const title = $("#pdf-title").value.trim();
  const year = $("#pdf-year").value;
  const button = $("#upload-button");
  const message = $("#upload-message");
  button.disabled = true;
  message.textContent = "Import du PDF…";
  try {
    if (file.size > 100 * 1024 * 1024) throw new Error("Le PDF dépasse la limite de 100 Mio.");
    const params = new URLSearchParams({ title, report_year: year, filename: file.name });
    const document = await post(`/api/admin/documents?${params}`, {
      headers: { "Content-Type": "application/pdf" },
      body: file
    });
    await post(`/api/admin/documents/${document.document_id}/ingest`);
    message.textContent = "PDF importé. Traitement en cours…";
    await loadJobs();
    scheduleJobRefresh();
  } catch (error) {
    message.textContent = error.message;
    button.disabled = false;
  }
});

loadOverview().catch(error => {
  $("#health-label").textContent = "API indisponible";
  $("#document-title").textContent = "Impossible de charger l’administration";
  console.error(error);
});
