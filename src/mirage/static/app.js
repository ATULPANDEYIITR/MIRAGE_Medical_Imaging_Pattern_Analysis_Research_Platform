"use strict";

const state = {
  studies: [],
  analyses: [],
  selectedStudyId: "",
  offset: 0,
  limit: 20,
  total: 0,
  currentUser: null,
};

const byId = (id) => document.getElementById(id);

function readCookie(name) {
  const prefix = name + "=";
  const match = document.cookie.split("; ").find((part) => part.startsWith(prefix));
  return match ? decodeURIComponent(match.slice(prefix.length)) : "";
}

async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  const csrf = readCookie("mirage_csrf");
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrf) {
    headers.set("X-MIRAGE-CSRF", csrf);
  }
  const response = await fetch(path, {
    cache: "no-store",
    ...options,
    method,
    headers,
  });
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json") ? await response.json() : null;
  if (!response.ok) {
    const detail = body && body.detail;
    const message = typeof detail === "string" ? detail : detail && detail.message;
    throw new Error(message || "The request could not be completed.");
  }
  return body;
}

function showLogin(message = "") {
  state.currentUser = null;
  byId("workspace").classList.add("hidden");
  byId("login-screen").classList.remove("hidden");
  byId("user-identity").classList.add("hidden");
  byId("logout-button").classList.add("hidden");
  byId("login-message").textContent = message;
}

function applyRoleUI() {
  const user = state.currentUser;
  if (!user) return;
  byId("user-identity").textContent = user.username + " · " + user.role;
  byId("user-identity").classList.remove("hidden");
  byId("logout-button").classList.remove("hidden");
  byId("admin-panel").classList.toggle("hidden", user.role !== "admin");
  byId("study-form").classList.toggle("hidden", user.role === "viewer");
  byId("analysis-panel").classList.toggle("hidden", user.role === "viewer");
  document.querySelectorAll(".study-archive").forEach((button) => {
    button.classList.toggle("hidden", user.role === "viewer");
  });
}

function showWorkspace(user) {
  state.currentUser = user;
  byId("login-screen").classList.add("hidden");
  byId("workspace").classList.remove("hidden");
  applyRoleUI();
}

async function loadUsers() {
  if (!state.currentUser || state.currentUser.role !== "admin") return;
  const result = await api("/api/v1/users?limit=100");
  const body = byId("user-rows");
  body.replaceChildren();
  result.items.forEach((user) => {
    const row = document.createElement("tr");
    const username = document.createElement("td");
    username.textContent = user.username;
    const roleCell = document.createElement("td");
    const role = document.createElement("select");
    ["admin", "researcher", "viewer"].forEach((value) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      role.append(option);
    });
    role.value = user.role;
    const isSelf = user.id === state.currentUser.id;
    role.disabled = isSelf;
    roleCell.append(role);
    const statusCell = document.createElement("td");
    statusCell.textContent = user.is_active ? "Active" : "Disabled";
    const actionCell = document.createElement("td");
    const action = document.createElement("button");
    action.type = "button";
    action.className = "row-link";
    action.textContent = isSelf ? "Current account" : (user.is_active ? "Disable" : "Enable");
    action.disabled = isSelf;
    action.addEventListener("click", async () => {
      action.disabled = true;
      try {
        await api("/api/v1/users/" + encodeURIComponent(user.id), {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            role: role.value,
            is_active: !user.is_active,
          }),
        });
        byId("user-message").textContent = "Account access updated.";
        await loadUsers();
      } catch (error) {
        byId("user-message").textContent = error.message;
      } finally {
        action.disabled = false;
      }
    });
    if (!isSelf) {
      const saveRole = document.createElement("button");
      saveRole.type = "button";
      saveRole.className = "row-link";
      saveRole.textContent = "Save role";
      saveRole.addEventListener("click", async () => {
        saveRole.disabled = true;
        try {
          await api("/api/v1/users/" + encodeURIComponent(user.id), {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ role: role.value }),
          });
          byId("user-message").textContent = "Account role updated.";
          await loadUsers();
        } catch (error) {
          byId("user-message").textContent = error.message;
        } finally {
          saveRole.disabled = false;
        }
      });
      actionCell.append(saveRole, document.createTextNode(" · "));
    }
    actionCell.append(action);
    row.append(username, roleCell, statusCell, actionCell);
    body.append(row);
  });
  if (result.items.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.className = "empty-state";
    cell.textContent = "No user accounts.";
    row.append(cell);
    body.append(row);
  }
}

async function loadAuditEvents() {
  if (!state.currentUser || state.currentUser.role !== "admin") return;
  const result = await api("/api/v1/audit-events?limit=50");
  const body = byId("audit-rows");
  body.replaceChildren();
  if (result.items.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 5;
    cell.className = "empty-state";
    cell.textContent = "No activity events have been recorded.";
    row.append(cell);
    body.append(row);
    return;
  }
  result.items.forEach((event) => {
    const row = document.createElement("tr");
    const actor = document.createElement("td");
    actor.textContent = event.actor_username || "System";
    const action = document.createElement("td");
    action.textContent = event.action;
    const resource = document.createElement("td");
    resource.textContent = event.resource_type +
      (event.resource_id ? " · " + event.resource_id.slice(0, 8) : "");
    const created = document.createElement("td");
    created.textContent = formatDate(event.created_at);
    const requestId = document.createElement("td");
    requestId.textContent = event.request_id ? event.request_id.slice(0, 12) : "—";
    if (event.request_id) requestId.title = event.request_id;
    row.append(actor, action, resource, created, requestId);
    body.append(row);
  });
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString(undefined, { timeZone: "UTC", dateStyle: "medium", timeStyle: "short" });
}

function formatNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 }).format(value);
}

function showMessage(message, kind = "") {
  const element = byId("analysis-message");
  element.textContent = message;
  element.className = "message" + (kind ? " " + kind : "");
}

function setServiceStatus(ready, label) {
  byId("service-status").textContent = label;
  const dot = document.querySelector(".status-dot");
  dot.className = "status-dot " + (ready ? "ready" : "failed");
}

async function loadSummary() {
  const summary = await api("/api/v1/dashboard/summary");
  byId("metric-active").textContent = summary.active_studies;
  byId("metric-archived").textContent = summary.archived_studies;
  byId("metric-analyses").textContent = summary.total_analyses;
  byId("metric-latest").textContent = formatDate(summary.latest_analysis_at);
}

function createStudyCard(study) {
  const container = document.createElement("div");
  container.className = "study-card";

  const selectButton = document.createElement("button");
  selectButton.type = "button";
  selectButton.className = "study-item" + (study.id === state.selectedStudyId ? " selected" : "");
  const title = document.createElement("strong");
  title.textContent = study.name;
  const description = document.createElement("span");
  description.textContent = study.description || "No description";
  const status = document.createElement("span");
  status.className = "study-status" + (study.status === "archived" ? " archived" : "");
  status.textContent = study.status;
  selectButton.append(title, description, status);
  selectButton.addEventListener("click", () => {
    state.selectedStudyId = study.id;
    state.offset = 0;
    refreshWorkspace().catch((error) => showMessage(error.message, "error"));
  });

  const archiveButton = document.createElement("button");
  archiveButton.type = "button";
  archiveButton.className = "study-archive";
  archiveButton.hidden = state.currentUser?.role === "viewer";
  archiveButton.textContent = study.status === "archived" ? "Reopen" : "Archive";
  archiveButton.setAttribute(
    "aria-label",
    (study.status === "archived" ? "Reopen " : "Archive ") + study.name
  );
  archiveButton.addEventListener("click", async () => {
    archiveButton.disabled = true;
    try {
      const statusValue = study.status === "archived" ? "active" : "archived";
      await api("/api/v1/studies/" + encodeURIComponent(study.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: statusValue }),
      });
      if (state.selectedStudyId === study.id && statusValue === "archived") {
        state.selectedStudyId = "";
        state.offset = 0;
      }
      await refreshWorkspace();
      showMessage(statusValue === "archived" ? "Study archived." : "Study reopened.", "success");
    } catch (error) {
      showMessage(error.message, "error");
    } finally {
      archiveButton.disabled = false;
    }
  });

  container.append(selectButton, archiveButton);
  return container;
}

async function loadStudies() {
  const query = byId("study-search").value.trim();
  const params = new URLSearchParams({ limit: "100" });
  if (query) params.set("q", query);
  const result = await api("/api/v1/studies?" + params.toString());
  state.studies = result.items;

  const list = byId("study-list");
  list.replaceChildren();
  if (state.studies.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = query ? "No matching studies." : "No studies yet. Create one to organize your work.";
    list.append(empty);
  } else {
    state.studies.forEach((study) => list.append(createStudyCard(study)));
  }

  const select = byId("analysis-study");
  const selected = state.selectedStudyId;
  select.replaceChildren();
  const unassigned = document.createElement("option");
  unassigned.value = "";
  unassigned.textContent = "No study / unassigned result";
  select.append(unassigned);
  state.studies.filter((study) => study.status === "active").forEach((study) => {
    const option = document.createElement("option");
    option.value = study.id;
    option.textContent = study.name;
    select.append(option);
  });
  select.value = selected;
}

async function loadAnalyses() {
  const params = new URLSearchParams({ limit: String(state.limit), offset: String(state.offset) });
  if (state.selectedStudyId) params.set("study_id", state.selectedStudyId);
  const result = await api("/api/v1/analyses?" + params.toString());
  state.analyses = result.items;
  state.total = result.total;
  renderAnalyses();
}

function renderAnalyses() {
  const rows = byId("analysis-rows");
  rows.replaceChildren();
  if (state.analyses.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 5;
    cell.className = "empty-state";
    cell.textContent = "No saved analyses in this view.";
    row.append(cell);
    rows.append(row);
  } else {
    state.analyses.forEach((record) => {
      const row = document.createElement("tr");
      const format = document.createElement("td");
      const formatText = document.createElement("strong");
      formatText.textContent = record.image_format;
      format.append(formatText);
      const study = document.createElement("td");
      study.textContent = record.study_name || "Unassigned";
      const date = document.createElement("td");
      date.textContent = formatDate(record.created_at);
      const shape = document.createElement("td");
      shape.textContent = (record.features.shape || []).join(" × ");
      const action = document.createElement("td");
      const view = document.createElement("button");
      view.type = "button";
      view.className = "row-link";
      view.textContent = "View";
      view.addEventListener("click", () => showAnalysis(record));
      action.append(view);
      row.append(format, study, date, shape, action);
      rows.append(row);
    });
  }
  const first = state.total === 0 ? 0 : state.offset + 1;
  const last = Math.min(state.offset + state.analyses.length, state.total);
  byId("page-status").textContent = first + "–" + last + " of " + state.total;
  byId("previous-page").disabled = state.offset === 0;
  byId("next-page").disabled = state.offset + state.limit >= state.total;
  byId("active-filter-label").textContent = state.selectedStudyId
    ? "Filtered to " + ((state.studies.find((item) => item.id === state.selectedStudyId) || {}).name || "selected study")
    : "All studies";
  byId("clear-filter").classList.toggle("hidden", !state.selectedStudyId);
  const exportLink = byId("export-link");
  exportLink.href = state.selectedStudyId
    ? "/api/v1/analyses/export.csv?study_id=" + encodeURIComponent(state.selectedStudyId)
    : "/api/v1/analyses/export.csv";
}

function showAnalysis(record) {
  byId("result-card").classList.remove("hidden");
  byId("result-title").textContent = "Saved analysis";
  byId("result-format").textContent = record.image_format;
  renderFeatures(record.features);
  byId("result-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function renderFeatures(features) {
  const fields = [
    ["Dimensions", (features.shape || []).join(" × ")],
    ["Voxel count", formatNumber(features.voxel_count)],
    ["Finite fraction", formatNumber(features.finite_fraction)],
    ["Intensity min", formatNumber(features.intensity_min)],
    ["Intensity max", formatNumber(features.intensity_max)],
    ["Intensity mean", formatNumber(features.intensity_mean)],
    ["Intensity std", formatNumber(features.intensity_std)],
    ["Entropy (bits)", formatNumber(features.intensity_entropy_bits)],
    ["Nonzero fraction", formatNumber(features.nonzero_fraction)],
    ["Mean gradient", formatNumber(features.gradient_magnitude_mean)],
  ];
  if (Object.prototype.hasOwnProperty.call(features, "laplacian_variance")) {
    fields.push(["Laplacian variance", formatNumber(features.laplacian_variance)]);
  }
  const grid = byId("feature-grid");
  grid.replaceChildren();
  fields.forEach(([label, value]) => {
    const card = document.createElement("div");
    card.className = "feature";
    const name = document.createElement("span");
    name.textContent = label;
    const number = document.createElement("strong");
    number.textContent = value;
    card.append(name, number);
    grid.append(card);
  });
}

async function refreshWorkspace() {
  await Promise.all([loadSummary(), loadStudies()]);
  await loadAnalyses();
  await loadUsers();
  await loadAuditEvents();
}

async function checkService() {
  try {
    const health = await api("/readyz");
    setServiceStatus(true, "Research service ready");
    byId("app-version").textContent = "v" + health.version;
  } catch (error) {
    setServiceStatus(false, "Service unavailable");
    showMessage("The research service is not ready: " + error.message, "error");
    throw error;
  }
}

byId("study-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    const payload = {
      name: byId("study-name").value,
      description: byId("study-description").value,
    };
    const result = await api("/api/v1/studies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.selectedStudyId = result.item.id;
    byId("study-form").reset();
    await refreshWorkspace();
    showMessage("Study created.", "success");
  } catch (error) {
    showMessage(error.message, "error");
  } finally {
    button.disabled = false;
  }
});

byId("analysis-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = byId("image-file").files[0];
  if (!file) {
    showMessage("Choose an image file first.", "error");
    return;
  }
  const button = byId("analyze-button");
  button.disabled = true;
  button.textContent = "Analyzing…";
  showMessage("Image is being decoded and analyzed. The source image is not retained.");
  try {
    const form = new FormData();
    form.append("file", file, file.name);
    if (byId("analysis-study").value) form.append("study_id", byId("analysis-study").value);
    const result = await api("/api/v1/analyze", { method: "POST", body: form });
    byId("result-card").classList.remove("hidden");
    byId("result-title").textContent = "Analysis saved";
    byId("result-format").textContent = result.format;
    renderFeatures(result.features);
    byId("image-file").value = "";
    byId("file-label").textContent = "Choose a medical image or volume";
    await refreshWorkspace();
    showMessage("Analysis completed and derived features were saved.", "success");
  } catch (error) {
    showMessage(error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "Run analysis";
  }
});

byId("image-file").addEventListener("change", () => {
  const file = byId("image-file").files[0];
  byId("file-label").textContent = file ? file.name + " · " + Math.round(file.size / 1024) + " KB" : "Choose a medical image or volume";
});
byId("study-search").addEventListener("input", () => {
  window.clearTimeout(window._mirageSearchTimer);
  window._mirageSearchTimer = window.setTimeout(() => loadStudies().catch((error) => showMessage(error.message, "error")), 200);
});
byId("refresh-button").addEventListener("click", () => refreshWorkspace().catch((error) => showMessage(error.message, "error")));
byId("clear-filter").addEventListener("click", () => {
  state.selectedStudyId = "";
  state.offset = 0;
  refreshWorkspace().catch((error) => showMessage(error.message, "error"));
});
byId("previous-page").addEventListener("click", () => {
  state.offset = Math.max(0, state.offset - state.limit);
  loadAnalyses().catch((error) => showMessage(error.message, "error"));
});
byId("next-page").addEventListener("click", () => {
  state.offset += state.limit;
  loadAnalyses().catch((error) => showMessage(error.message, "error"));
});

byId("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    const result = await api("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: byId("login-username").value,
        password: byId("login-password").value,
      }),
    });
    byId("login-form").reset();
    showWorkspace(result.user);
    await refreshWorkspace();
  } catch (error) {
    byId("login-message").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

byId("refresh-audit").addEventListener("click", () => {
  loadAuditEvents().catch((error) => {
    byId("user-message").textContent = error.message;
  });
});

byId("logout-button").addEventListener("click", async () => {
  try {
    await api("/api/v1/auth/logout", { method: "POST" });
  } catch {
    // Expired sessions are cleared locally below.
  }
  clientClearAuthentication();
  showLogin("You have signed out.");
});

function clientClearAuthentication() {
  document.cookie = "mirage_csrf=; Max-Age=0; path=/; SameSite=Lax";
}

byId("user-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    await api("/api/v1/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: byId("new-username").value,
        password: byId("new-user-password").value,
        role: byId("new-user-role").value,
      }),
    });
    byId("user-form").reset();
    byId("user-message").textContent = "Account created. Share the initial password securely.";
    await loadUsers();
  } catch (error) {
    byId("user-message").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

(async function initialize() {
  try {
    await checkService();
    const setup = await api("/api/v1/auth/setup-status");
    byId("setup-hint").classList.toggle("hidden", setup.initialized);
    try {
      const session = await api("/api/v1/auth/me");
      showWorkspace(session.user);
      await refreshWorkspace();
    } catch (error) {
      showLogin(setup.initialized ? "" : "Create the first administrator before signing in.");
    }
  } catch {
    showLogin("The research service is not ready. Check the service and try again.");
  }
})();
