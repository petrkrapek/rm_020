import { api } from "./api.js";
import { esc, openModal, roleBadgesHtml, toast } from "./ui.js";
import { renderDashboard } from "./views/dashboard.js";
import { renderQueue } from "./views/queue.js";
import { renderCatalog } from "./views/catalog.js";
import { renderVersions } from "./views/versions.js";
import { renderUsers } from "./views/users.js";

const state = {
  user: null,
  pendingQueueCount: 0,
  pendingConflictsCount: 0,
  route: "dashboard",
  sidebarOpen: false,
};

const ICONS = {
  dashboard: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/></svg>`,
  queue: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>`,
  catalog: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
  versions: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><path d="M18 9v2a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V9"/><path d="M12 13v2"/></svg>`,
  users: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
};

async function refreshBadges() {
  try {
    const data = await api.get("/api/auth/me");
    state.user = data.user;
    state.pendingQueueCount = data.pending_queue_count || 0;
    state.pendingConflictsCount = data.pending_conflicts_count || 0;
    updateSidebarBadges();
  } catch {
    // handled globally on 401
  }
}

function updateSidebarBadges() {
  const qBadge = document.getElementById("nav-queue-badge");
  if (!qBadge) return;
  const total = state.pendingQueueCount + state.pendingConflictsCount;
  if (total > 0) {
    qBadge.textContent = String(total);
    qBadge.className = state.pendingConflictsCount > 0 ? "nav-badge danger" : "nav-badge";
    qBadge.style.display = "inline-flex";
  } else {
    qBadge.style.display = "none";
  }
}

function getAllowedRoutes(user) {
  const routes = ["dashboard"];
  if (user.is_tester || user.is_admin || state.pendingQueueCount > 0 || state.pendingConflictsCount > 0) {
    routes.push("queue");
  }
  routes.push("catalog");
  if (user.is_admin) {
    routes.push("versions");
    routes.push("users");
  }
  return routes;
}

function navigate(route) {
  const allowed = getAllowedRoutes(state.user);
  state.route = allowed.includes(route) ? route : "dashboard";
  state.sidebarOpen = false;
  if (location.hash !== `#${state.route}`) {
    history.replaceState(null, "", `#${state.route}`);
  }
  renderShell();
  renderCurrentView();
}

function renderLogin(errorMsg = "") {
  const root = document.getElementById("app");
  root.innerHTML = `
    <div class="login-page">
      <div class="login-card">
        <div class="login-brand">
          <div class="login-brand-row">
            <div class="brand-mark">RM</div>
            <div>
              <h1>Release Manager</h1>
              <p>Evidence testování verzí NIS Chameleon</p>
            </div>
          </div>
          <p class="tiny" style="opacity:0.75;">Interní aplikace nemocničního IT pro přípravu nasazení nových verzí.</p>
        </div>
        <form class="login-form" id="login-form">
          ${errorMsg ? `<div class="form-error">${esc(errorMsg)}</div>` : ""}
          <div class="field">
            <label for="login-username">Uživatelské jméno</label>
            <input id="login-username" class="input" type="text" autocomplete="username" required autofocus placeholder="např. admin" />
          </div>
          <div class="field">
            <label for="login-password">Heslo</label>
            <input id="login-password" class="input" type="password" autocomplete="current-password" required placeholder="••••••••••••" />
          </div>
          <button type="submit" class="btn btn-primary" id="login-submit" style="width:100%; padding:10px 14px; margin-top:4px;">
            Přihlásit se
          </button>
        </form>
        <div class="login-foot">
          Lokální účty spravuje administrátor aplikace · Heslo má nejméně 12 znaků
        </div>
      </div>
    </div>
  `;

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("login-submit");
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    btn.disabled = true;
    btn.textContent = "Přihlašuji…";
    try {
      const res = await api.post("/api/auth/login", { username, password });
      state.user = res.user;
      state.pendingQueueCount = res.pending_queue_count || 0;
      state.pendingConflictsCount = res.pending_conflicts_count || 0;
      const hashRoute = location.hash.replace("#", "");
      state.route = hashRoute || (state.user.is_tester && !state.user.is_admin ? "queue" : "dashboard");
      const allowed = getAllowedRoutes(state.user);
      if (!allowed.includes(state.route)) state.route = "dashboard";
      renderShell();
      renderCurrentView();
      if (state.user.must_change_password) {
        openChangePasswordModal(true);
      }
    } catch (err) {
      renderLogin(err.message);
      const pw = document.getElementById("login-password");
      if (pw) pw.focus();
    }
  });
}

function openChangePasswordModal(forced = false) {
  openModal({
    title: forced ? "Povinná změna hesla" : "Změna hesla",
    locked: forced,
    bodyHtml: `
      ${forced ? `<div class="banner banner-warn">Administrátor nastavil dočasné heslo. Před pokračováním si prosím zvolte vlastní heslo (min. 12 znaků).</div>` : ""}
      <form id="chg-pw-form" style="display:flex; flex-direction:column; gap:12px;">
        <div id="chg-pw-err"></div>
        <div class="field">
          <label for="cur-pw">Současné heslo</label>
          <input id="cur-pw" type="password" class="input" required autocomplete="current-password" />
        </div>
        <div class="field">
          <label for="new-pw">Nové heslo (nejméně 12 znaků)</label>
          <input id="new-pw" type="password" class="input" required minlength="12" autocomplete="new-password" />
          <div class="form-hint" id="new-pw-hint">Zadejte alespoň 12 znaků.</div>
        </div>
        <div class="field">
          <label for="new-pw2">Potvrzení nového hesla</label>
          <input id="new-pw2" type="password" class="input" required minlength="12" autocomplete="new-password" />
        </div>
      </form>
    `,
    footerHtml: `
      ${forced ? "" : `<button class="btn" data-close="1">Zrušit</button>`}
      <button class="btn btn-primary" id="chg-pw-save">Uložit nové heslo</button>
    `,
    onMount(root, close) {
      const pwInput = root.querySelector("#new-pw");
      const hint = root.querySelector("#new-pw-hint");
      pwInput.addEventListener("input", () => {
        const len = pwInput.value.length;
        hint.textContent = len >= 12 ? `Délka hesla: ${len} znaků (v pořádku).` : `Délka hesla: ${len}/12 znaků.`;
        hint.style.color = len >= 12 ? "var(--ok-fg)" : "var(--warn-fg)";
      });
      root.querySelector("#chg-pw-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#chg-pw-err");
        errBox.innerHTML = "";
        const cur = root.querySelector("#cur-pw").value;
        const p1 = root.querySelector("#new-pw").value;
        const p2 = root.querySelector("#new-pw2").value;
        if (p1.length < 12) {
          errBox.innerHTML = `<div class="form-error">Heslo musí mít nejméně 12 znaků.</div>`;
          return;
        }
        if (p1 !== p2) {
          errBox.innerHTML = `<div class="form-error">Nová hesla se neshodují.</div>`;
          return;
        }
        try {
          await api.post("/api/auth/change-password", { current_password: cur, new_password: p1 });
          state.user.must_change_password = false;
          toast("Heslo bylo úspěšně změněno.", "ok");
          close();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

function renderShell() {
  const user = state.user;
  const totalQueue = state.pendingQueueCount + state.pendingConflictsCount;
  const allowed = getAllowedRoutes(user);

  const navItem = (id, label, badgeHtml = "") => {
    if (!allowed.includes(id)) return "";
    return `
      <button class="nav-btn ${state.route === id ? "active" : ""}" data-route="${id}">
        <span class="nav-btn-left">${ICONS[id]}<span>${esc(label)}</span></span>
        ${badgeHtml}
      </button>
    `;
  };

  const roles = [];
  if (user.is_admin) roles.push("Administrátor");
  if (user.is_tester) roles.push("Tester");
  if (user.is_supervisor) roles.push("Dohled");

  const root = document.getElementById("app");
  root.innerHTML = `
    <div class="app-shell">
      <aside class="sidebar ${state.sidebarOpen ? "open" : ""}" id="sidebar">
        <div class="sidebar-header">
          <div class="brand-mark">RM</div>
          <div class="sidebar-title">
            <strong>Release Manager</strong>
            <span>NIS Chameleon</span>
          </div>
        </div>
        <nav class="sidebar-nav" aria-label="Hlavní navigace">
          <div class="nav-section-label">Testování</div>
          ${navItem("dashboard", "Dashboard")}
          ${navItem(
            "queue",
            "Moje fronta testů",
            `<span id="nav-queue-badge" class="nav-badge ${state.pendingConflictsCount > 0 ? "danger" : ""}" style="display:${totalQueue > 0 ? "inline-flex" : "none"}">${totalQueue}</span>`
          )}
          ${navItem("catalog", "Skupiny a scénáře")}
          ${
            user.is_admin
              ? `<div class="nav-section-label">Správa</div>
                 ${navItem("versions", "Správa verzí")}
                 ${navItem("users", "Uživatelé")}`
              : ""
          }
        </nav>
        <div class="sidebar-footer">
          <div class="user-box-name" title="${esc(user.full_name)}">${esc(user.full_name)}</div>
          <div class="user-box-login">@${esc(user.username)}</div>
          <div class="user-role-pills">
            ${roles.map((r) => `<span class="role-pill-dark">${esc(r)}</span>`).join("")}
          </div>
          <div class="sidebar-actions">
            <button class="btn" id="btn-change-pw">Heslo</button>
            <button class="btn" id="btn-logout">Odhlásit</button>
          </div>
        </div>
      </aside>
      <div class="main-area">
        <div class="mobile-topbar">
          <div style="display:flex; align-items:center; gap:9px;">
            <button class="btn btn-xs" id="btn-menu-toggle" style="background:rgba(255,255,255,0.12); color:#fff; border-color:rgba(255,255,255,0.2);">☰ Menu</button>
            <strong style="font-size:0.95rem;">Release Manager · NIS Chameleon</strong>
          </div>
        </div>
        <main class="page-content" id="view-root"></main>
      </div>
    </div>
  `;

  root.querySelectorAll("[data-route]").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.route));
  });
  document.getElementById("btn-change-pw").addEventListener("click", () => openChangePasswordModal(false));
  document.getElementById("btn-logout").addEventListener("click", async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      // ignore
    }
    state.user = null;
    history.replaceState(null, "", location.pathname);
    renderLogin();
  });
  const menuBtn = document.getElementById("btn-menu-toggle");
  if (menuBtn) {
    menuBtn.addEventListener("click", () => {
      document.getElementById("sidebar").classList.toggle("open");
    });
  }
}

async function renderCurrentView() {
  const container = document.getElementById("view-root");
  if (!container) return;
  container.innerHTML = `<div class="card card-pad muted">Načítám…</div>`;
  const ctx = {
    user: state.user,
    navigate,
    refreshBadges,
    refreshView: renderCurrentView,
  };
  try {
    if (state.route === "dashboard") {
      await renderDashboard(container, ctx);
    } else if (state.route === "queue") {
      await renderQueue(container, ctx);
    } else if (state.route === "catalog") {
      await renderCatalog(container, ctx);
    } else if (state.route === "versions") {
      await renderVersions(container, ctx);
    } else if (state.route === "users") {
      await renderUsers(container, ctx);
    }
  } catch (err) {
    container.innerHTML = `<div class="banner banner-err"><strong>Chyba načítání:</strong> ${esc(err.message)}</div>`;
  }
}

window.addEventListener("rm:unauthorized", () => {
  state.user = null;
  document.getElementById("modal-root").innerHTML = "";
  document.getElementById("drawer-root").innerHTML = "";
  renderLogin("Vaše relace vypršela. Přihlaste se prosím znovu.");
});

window.addEventListener("hashchange", () => {
  if (!state.user) return;
  const r = location.hash.replace("#", "");
  if (r && r !== state.route) {
    navigate(r);
  }
});

async function bootstrap() {
  try {
    const res = await api.get("/api/auth/me");
    state.user = res.user;
    state.pendingQueueCount = res.pending_queue_count || 0;
    state.pendingConflictsCount = res.pending_conflicts_count || 0;
    const hashRoute = location.hash.replace("#", "");
    const allowed = getAllowedRoutes(state.user);
    state.route = allowed.includes(hashRoute) ? hashRoute : "dashboard";
    renderShell();
    renderCurrentView();
    if (state.user.must_change_password) {
      openChangePasswordModal(true);
    }
  } catch {
    renderLogin();
  }
}

bootstrap();
