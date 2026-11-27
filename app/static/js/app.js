const TOKEN_KEY = "mini_crm_token";
const THEME_KEY = "mini_crm_theme";

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

/* ==========================================================================
   Theme Management (Clean Light by default + Dark mode)
   ========================================================================== */
function getTheme() {
  return localStorage.getItem(THEME_KEY) || "light";
}

function setTheme(theme) {
  localStorage.setItem(THEME_KEY, theme);
  document.documentElement.setAttribute("data-theme", theme);
  const icon = document.getElementById("theme-toggle-icon");
  if (icon) {
    if (theme === "dark") {
      // Sun icon
      icon.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>`;
    } else {
      // Moon icon
      icon.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>`;
    }
  }
}

function toggleTheme() {
  const current = getTheme();
  setTheme(current === "dark" ? "light" : "dark");
}

/* ==========================================================================
   Mobile Sidebar Toggle
   ========================================================================== */
function toggleMobileSidebar(show) {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  if (!sidebar) return;
  const isOpen = sidebar.classList.contains("open");
  const target = typeof show === "boolean" ? show : !isOpen;
  sidebar.classList.toggle("open", target);
  if (backdrop) backdrop.classList.toggle("open", target);
}

/* ==========================================================================
   API Client with Bearer Authentication
   ========================================================================== */
async function apiFetch(url, options = {}) {
  const token = getToken();
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(url, { ...options, headers });

  if (response.status === 401) {
    clearToken();
    if (!window.location.pathname.startsWith("/login") && !window.location.pathname.startsWith("/register")) {
      window.location.href = "/login";
    }
    throw new Error("Unauthorized");
  }

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const msg = Array.isArray(data.detail)
      ? data.detail.map((e) => e.msg || JSON.stringify(e)).join("; ")
      : typeof data.detail === "string"
        ? data.detail
        : data.detail
          ? JSON.stringify(data.detail)
          : "Request failed";
    throw new Error(msg);
  }
  return data;
}

/* ==========================================================================
   User Auth & Identity Hydration
   ========================================================================== */
async function requireAuth() {
  if (!getToken()) {
    window.location.href = "/login";
    return null;
  }
  try {
    const user = await apiFetch("/api/auth/me");
    
    // Topbar name & avatar
    const nameEl = document.getElementById("topbar-user-name");
    if (nameEl) nameEl.textContent = user.full_name;

    const avatarEl = document.getElementById("topbar-user-avatar");
    if (avatarEl) avatarEl.textContent = (user.full_name || "U")[0].toUpperCase();

    // Sidebar bottom profile card
    const sideNameEl = document.getElementById("sidebar-user-name");
    if (sideNameEl) sideNameEl.textContent = user.full_name;

    const sideAvatarEl = document.getElementById("sidebar-user-avatar");
    if (sideAvatarEl) sideAvatarEl.textContent = (user.full_name || "U")[0].toUpperCase();

    const sideRoleEl = document.getElementById("sidebar-user-role");
    if (sideRoleEl) {
      const isAdm = (user.role || "").toLowerCase() === "admin";
      sideRoleEl.textContent = isAdm ? "Admin" : "Manager";
      sideRoleEl.className = `user-role-badge ${isAdm ? "role-admin" : "role-manager"}`;
    }

    return user;
  } catch {
    return null;
  }
}

async function logoutUser() {
  try {
    await fetch("/api/auth/logout", { method: "POST" });
  } finally {
    clearToken();
    window.location.href = "/login";
  }
}

/* ==========================================================================
   Modals, Alerts & Toasts
   ========================================================================== */
function showAlert(id, message, type = "error") {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = message;
  el.className = `alert alert-${type}`;
  el.style.display = "block";
}

function hideAlert(id) {
  const el = document.getElementById(id);
  if (el) el.style.display = "none";
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("open");
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("open");
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
    toggleMobileSidebar(false);
  }
});

document.addEventListener("click", (e) => {
  if (e.target.classList && e.target.classList.contains("modal-backdrop")) {
    e.target.classList.remove("open");
  }
});

function statusBadgeClass(status) {
  const s = (status || "").toLowerCase();
  if (s === "new") return "badge badge-new";
  if (s === "in progress") return "badge badge-progress";
  if (s === "won" || s === "converted") return "badge badge-won";
  if (s === "qualified") return "badge badge-qualified";
  if (s === "lost" || s === "rejected") return "badge badge-lost";
  return "badge";
}

function formatCurrency(amount) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(Number(amount || 0));
}

function formatDate(isoString) {
  if (!isoString) return "";
  return new Date(isoString).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function showToast(message, type = "success") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "toast-container";
    document.body.appendChild(container);
  }
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 3200);
}

function setButtonLoading(btn, isLoading, loadingText) {
  if (!btn) return;
  if (isLoading) {
    btn.dataset.originalText = btn.textContent;
    btn.disabled = true;
    btn.innerHTML = `<span style="display:inline-block;width:12px;height:12px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:spin 0.6s linear infinite;margin-right:6px;vertical-align:middle;"></span>${loadingText}`;
  } else {
    btn.disabled = false;
    if (btn.dataset.originalText) {
      btn.textContent = btn.dataset.originalText;
    }
  }
}

/* Add spinner keyframe if not present */
if (!document.getElementById("spin-style")) {
  const s = document.createElement("style");
  s.id = "spin-style";
  s.textContent = "@keyframes spin { to { transform: rotate(360deg); } }";
  document.head.appendChild(s);
}

// Initialize theme on load
document.addEventListener("DOMContentLoaded", () => {
  setTheme(getTheme());
  if (getToken()) {
    updateSidebarBadge();
  }
});

/* ==========================================================================
   CRM Utilities: Debounce, Tags, Tabs, Comments, Validation Modals
   ========================================================================== */

function debounce(func, wait = 300) {
  let timeout;
  return function (...args) {
    clearTimeout(timeout);
    timeout = setTimeout(() => func.apply(this, args), wait);
  };
}

async function updateSidebarBadge() {
  try {
    const stats = await apiFetch("/api/dashboard/stats");
    const badge = document.getElementById("sidebar-overdue-badge");
    if (badge) {
      if (stats.overdue_tasks_count > 0) {
        badge.textContent = stats.overdue_tasks_count;
        badge.style.display = "inline-flex";
      } else {
        badge.style.display = "none";
      }
    }
  } catch {
    // ignore
  }
}

async function sendTelegramSummary() {
  try {
    const res = await apiFetch("/api/telegram/notify-overdue", { method: "POST" });
    showToast(`Сводка отправлена в Telegram (${res.count} задач)`, "success");
  } catch (err) {
    showToast(err.message || "Ошибка отправки в Telegram", "error");
  }
}

function getTagChipClass(tag) {
  const t = (tag || "").toLowerCase().trim();
  if (t === "vip") return "tag-chip tag-chip-vip";
  if (t === "срочно" || t === "urgent") return "tag-chip tag-chip-urgent";
  if (t === "сайты" || t === "websites" || t === "web") return "tag-chip tag-chip-sites";
  if (t === "интеграции" || t === "integrations" || t === "api") return "tag-chip tag-chip-integrations";
  return "tag-chip";
}

function renderTagChips(tags) {
  if (!Array.isArray(tags) || !tags.length) return "";
  return tags
    .map((t) => `<span class="${getTagChipClass(t)}">${escapeHtml(t)}</span>`)
    .join(" ");
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

const PRESET_TAGS = ["VIP", "Срочно", "Сайты", "Интеграции"];

function setupTagSelector(containerId, initialTags = [], onChange = null) {
  const container = document.getElementById(containerId);
  if (!container) return;
  let activeTags = [...initialTags];

  function render() {
    container.innerHTML = `
      <div class="quick-tags-row">
        ${PRESET_TAGS.map(
          (t) => `
          <button type="button" class="tag-select-btn ${activeTags.includes(t) ? "selected" : ""}" data-tag="${t}">
            ${activeTags.includes(t) ? "✓ " : "+ "}${t}
          </button>`
        ).join("")}
      </div>
      <div style="display:flex;gap:6px;margin-top:6px;">
        <input type="text" class="input input-sm" id="${containerId}-custom-input" placeholder="Добавить свой тег..." style="flex:1;">
        <button type="button" class="btn btn-secondary btn-xs" id="${containerId}-custom-add">+ Тег</button>
      </div>
      <div class="tags-cell" style="margin-top:6px;" id="${containerId}-active-tags">
        ${activeTags
          .map(
            (t) => `
          <span class="${getTagChipClass(t)}" style="cursor:pointer;" title="Нажмите, чтобы удалить" data-remove-tag="${t}">
            ${escapeHtml(t)} ✕
          </span>`
          )
          .join("")}
      </div>
    `;

    container.querySelectorAll(".tag-select-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tag = btn.dataset.tag;
        if (activeTags.includes(tag)) {
          activeTags = activeTags.filter((x) => x !== tag);
        } else {
          activeTags.push(tag);
        }
        render();
        if (onChange) onChange(activeTags);
      });
    });

    const addBtn = document.getElementById(`${containerId}-custom-add`);
    const customInput = document.getElementById(`${containerId}-custom-input`);
    const handleAdd = () => {
      const val = customInput.value.trim();
      if (val && !activeTags.includes(val)) {
        activeTags.push(val);
        customInput.value = "";
        render();
        if (onChange) onChange(activeTags);
      }
    };
    if (addBtn) addBtn.onclick = handleAdd;
    if (customInput) {
      customInput.onkeydown = (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          handleAdd();
        }
      };
    }

    container.querySelectorAll("[data-remove-tag]").forEach((el) => {
      el.addEventListener("click", () => {
        const tag = el.dataset.removeTag;
        activeTags = activeTags.filter((x) => x !== tag);
        render();
        if (onChange) onChange(activeTags);
      });
    });
  }

  render();
  return {
    getTags: () => activeTags,
    setTags: (newTags) => {
      activeTags = [...newTags];
      render();
    },
  };
}

/* Modal Tab Switching */
function switchTab(modalId, tabName) {
  const modal = document.getElementById(modalId);
  if (!modal) return;
  modal.querySelectorAll(".modal-tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  modal.querySelectorAll(".modal-tab-content").forEach((pane) => {
    pane.classList.toggle("active", pane.dataset.tabPane === tabName);
  });
}

/* Comments Loader & Submitter */
async function loadComments(entityType, entityId, listId) {
  const listEl = document.getElementById(listId);
  if (!listEl) return;
  listEl.innerHTML = `<div class="empty-state" style="padding:16px;">Загрузка комментариев...</div>`;
  try {
    const comments = await apiFetch(`/api/${entityType}/${entityId}/comments`);
    if (!comments.length) {
      listEl.innerHTML = `<div class="empty-state" style="padding:16px;">Заметок пока нет. Напишите первый комментарий.</div>`;
      return;
    }
    listEl.innerHTML = comments
      .map(
        (c) => `
      <div class="comment-bubble">
        <div class="comment-meta">
          <span class="comment-author-name">${escapeHtml(c.user_full_name || "Менеджер")}</span>
          <span class="comment-time">${formatDate(c.created_at)}</span>
        </div>
        <div class="comment-text">${escapeHtml(c.text)}</div>
      </div>`
      )
      .join("");
    listEl.scrollTop = listEl.scrollHeight;
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

async function submitComment(entityType, entityId, inputId, listId) {
  const input = document.getElementById(inputId);
  if (!input) return;
  const text = input.value.trim();
  if (!text) return;
  try {
    await apiFetch(`/api/${entityType}/${entityId}/comments`, {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    input.value = "";
    loadComments(entityType, entityId, listId);
    showToast("Комментарий добавлен", "success");
  } catch (err) {
    showToast(err.message || "Ошибка добавления комментария", "error");
  }
}

/* Quick Tasks in Entity Modal */
async function loadEntityTasks(entityType, entityId, listId) {
  const listEl = document.getElementById(listId);
  if (!listEl) return;
  listEl.innerHTML = `<div class="empty-state" style="padding:16px;">Загрузка задач...</div>`;
  try {
    const param = entityType === "deal" ? `deal_id=${entityId}` : `client_id=${entityId}`;
    const tasks = await apiFetch(`/api/tasks?${param}`);
    if (!tasks.length) {
      listEl.innerHTML = `<div class="empty-state" style="padding:16px;">Нет привязанных задач. Создайте задачу ниже.</div>`;
      return;
    }
    listEl.innerHTML = tasks
      .map(
        (t) => `
      <div style="display:flex;align-items:center;justify-content:space-between;padding:8px 10px;background:var(--bg-subtle);border-radius:var(--radius-sm);margin-bottom:6px;border:1px solid var(--border);">
        <div style="display:flex;align-items:center;gap:8px;">
          <input type="checkbox" ${t.is_done ? "checked" : ""} onchange="toggleTaskDone(${t.id}, () => loadEntityTasks('${entityType}', ${entityId}, '${listId}'))">
          <span style="font-size:13px;${t.is_done ? "text-decoration:line-through;color:var(--text-muted);" : "font-weight:500;"}">${escapeHtml(t.title)}</span>
        </div>
        <span style="font-size:11px;color:var(--text-muted);">${t.due_date ? formatDate(t.due_date) : "Без срока"}</span>
      </div>`
      )
      .join("");
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

async function toggleTaskDone(taskId, onDone) {
  try {
    await apiFetch(`/api/tasks/${taskId}/toggle`, { method: "PATCH" });
    if (onDone) onDone();
    updateSidebarBadge();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function quickCreateTask(entityType, entityId, titleId, dateId, listId) {
  const titleInput = document.getElementById(titleId);
  const dateInput = document.getElementById(dateId);
  if (!titleInput) return;
  const title = titleInput.value.trim();
  if (!title) return;
  const due_date = dateInput && dateInput.value ? dateInput.value : null;

  const payload = {
    title,
    due_date,
    deal_id: entityType === "deal" ? entityId : null,
    client_id: entityType === "client" ? entityId : null,
  };

  try {
    await apiFetch("/api/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    titleInput.value = "";
    if (dateInput) dateInput.value = "";
    loadEntityTasks(entityType, entityId, listId);
    updateSidebarBadge();
    showToast("Задача создана", "success");
  } catch (err) {
    showToast(err.message || "Ошибка создания задачи", "error");
  }
}

/* History in Entity Modal */
async function loadEntityHistory(entityType, entityId, listId) {
  const listEl = document.getElementById(listId);
  if (!listEl) return;
  listEl.innerHTML = `<div class="empty-state" style="padding:16px;">Загрузка истории...</div>`;
  try {
    const logs = await apiFetch(`/api/history/${entityType}/${entityId}`);
    if (!logs.length) {
      listEl.innerHTML = `<div class="empty-state" style="padding:16px;">История изменений пуста.</div>`;
      return;
    }
    listEl.innerHTML = logs
      .map(
        (log) => `
      <div style="padding:8px 10px;background:var(--bg-subtle);border-radius:var(--radius-sm);margin-bottom:6px;border:1px solid var(--border);font-size:12px;">
        <div style="display:flex;justify-content:space-between;color:var(--text-muted);margin-bottom:2px;">
          <span>${log.action === "automation_triggered" ? "🤖 <b>Робот</b>" : "Событие: " + escapeHtml(log.action)}</span>
          <span>${formatDate(log.created_at)}</span>
        </div>
        <div style="color:var(--text);font-weight:500;">
          ${log.new_value ? escapeHtml(log.new_value) : ""}
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}
