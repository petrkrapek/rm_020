import { api } from "./api.js";
import { bindPasswordHint, brandMark, closeAllLayers, errorNotice, esc, MIN_PASSWORD, notice, openModal, toast } from "./ui.js";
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
    qBadge.className = state.pendingConflictsCount > 0 ? "count count-bad" : "count";
  }
  qBadge.hidden = total === 0;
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
  if (location.hash !== `#${state.route}`) {
    history.replaceState(null, "", `#${state.route}`);
  }
  renderShell();
  renderCurrentView();
  document.getElementById("view-root").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

function renderLogin(errorMsg = "", username = "") {
  const root = document.getElementById("app");
  root.innerHTML = `
    <main class="login">
      <div class="sheet login-sheet stack">
        ${brandMark()}
        <div>
          <h1>Release Manager</h1>
          <p class="soft">Evidence testování verzí NIS Chameleon</p>
        </div>
        <form class="stack" id="login-form">
          ${errorMsg ? errorNotice(errorMsg) : ""}
          <div class="field">
            <label for="login-username">Uživatelské jméno</label>
            <input id="login-username" class="input" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" required autofocus value="${esc(username)}" />
          </div>
          <div class="field">
            <label for="login-password">Heslo</label>
            <input id="login-password" class="input" type="password" autocomplete="current-password" required />
          </div>
          <button type="submit" class="btn btn-primary btn-wide" id="login-submit">Přihlásit se</button>
        </form>
        <p class="small soft">Nemáte účet nebo jste zapomněli heslo? Obraťte se na administrátora aplikace.</p>
      </div>
    </main>
  `;

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("login-submit");
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    btn.disabled = true;
    btn.textContent = "Přihlašuji vás…";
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
      renderLogin(err.message, username);
      const pw = document.getElementById("login-password");
      if (pw) pw.focus();
    }
  });
}

function openChangePasswordModal(forced = false) {
  openModal({
    title: forced ? "Zvolte si vlastní heslo" : "Změnit heslo",
    locked: forced,
    bodyHtml: `
      ${forced ? `<p>Přihlásili jste se dočasným heslem od administrátora. Než budete pokračovat, nastavte si vlastní.</p>` : ""}
      <div id="chg-pw-err"></div>
      <form id="chg-pw-form" class="stack">
        <div class="field">
          <label for="cur-pw">${forced ? "Dočasné heslo" : "Současné heslo"}</label>
          <input id="cur-pw" type="password" class="input" required autocomplete="current-password" />
        </div>
        <div class="field">
          <label for="new-pw">Nové heslo</label>
          <input id="new-pw" type="password" class="input" required autocomplete="new-password" aria-describedby="new-pw-hint" />
          <div class="field-hint" id="new-pw-hint"></div>
        </div>
        <div class="field">
          <label for="new-pw2">Nové heslo znovu</label>
          <input id="new-pw2" type="password" class="input" required autocomplete="new-password" />
        </div>
      </form>
    `,
    footerHtml: `
      ${forced ? "" : `<button type="button" class="btn" data-close="1">Zrušit</button>`}
      <button type="submit" form="chg-pw-form" class="btn btn-primary">Změnit heslo</button>
    `,
    onMount(root, close) {
      bindPasswordHint(root.querySelector("#new-pw"), root.querySelector("#new-pw-hint"));
      root.querySelector("#chg-pw-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = root.querySelector("#chg-pw-err");
        errBox.innerHTML = "";
        const cur = root.querySelector("#cur-pw").value;
        const p1 = root.querySelector("#new-pw").value;
        const p2 = root.querySelector("#new-pw2").value;
        if (p1.length < MIN_PASSWORD) {
          errBox.innerHTML = errorNotice(`Nové heslo je krátké. Zadejte nejméně ${MIN_PASSWORD} znaků.`);
          return;
        }
        if (p1 !== p2) {
          errBox.innerHTML = errorNotice("Nová hesla se neshodují. Zadejte je znovu.");
          return;
        }
        try {
          await api.post("/api/auth/change-password", { current_password: cur, new_password: p1 });
          state.user.must_change_password = false;
          toast("Heslo je změněné.", "ok");
          close();
          if (forced) {
            // Do změny hesla server nic dalšího nepovolil, obrazovku je potřeba načíst znovu.
            await refreshBadges();
            renderShell();
            renderCurrentView();
          }
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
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
      <button type="button" class="nav-btn" data-route="${id}" ${state.route === id ? `aria-current="page"` : ""}>
        <span>${esc(label)}</span>${badgeHtml}
      </button>
    `;
  };

  const roles = [];
  if (user.is_admin) roles.push("administrátor");
  if (user.is_tester) roles.push("tester");
  if (user.is_supervisor) roles.push("dohled");
  const roleText = roles.join(", ");

  const root = document.getElementById("app");
  root.innerHTML = `
    <div class="app-shell">
      <header class="topbar">
        <button type="button" class="btn btn-s" id="btn-menu-toggle" aria-controls="sidebar" aria-expanded="false">Menu</button>
        <strong>Release Manager</strong>
      </header>
      <aside class="sidebar" id="sidebar">
        <div class="brand">
          ${brandMark()}
          <div>
            <strong>Release Manager</strong>
            <span>NIS Chameleon</span>
          </div>
        </div>
        <nav class="nav" aria-label="Hlavní navigace">
          ${navItem("dashboard", "Přehled verze")}
          ${navItem(
            "queue",
            "Moje testy",
            `<span id="nav-queue-badge" class="count ${state.pendingConflictsCount > 0 ? "count-bad" : ""}" ${totalQueue > 0 ? "" : "hidden"}>${totalQueue}</span>`
          )}
          ${navItem("catalog", "Skupiny a scénáře")}
          ${user.is_admin ? `<div class="nav-gap"></div>${navItem("versions", "Správa verzí")}${navItem("users", "Uživatelé")}` : ""}
        </nav>
        <div class="account">
          <div class="account-name">${esc(user.full_name)}</div>
          <div class="small soft">${esc(roleText.charAt(0).toUpperCase() + roleText.slice(1))}</div>
          <div class="row">
            <button type="button" class="btn btn-quiet btn-s" id="btn-change-pw">Změnit heslo</button>
            <button type="button" class="btn btn-quiet btn-s" id="btn-logout">Odhlásit se</button>
          </div>
        </div>
      </aside>
      <div class="nav-scrim" id="nav-scrim"></div>
      <div class="main-area">
        <main class="page" id="view-root" tabindex="-1"></main>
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
  const setMenu = (open) => {
    document.getElementById("sidebar").classList.toggle("is-open", open);
    menuBtn.setAttribute("aria-expanded", String(open));
  };
  menuBtn.addEventListener("click", () => setMenu(menuBtn.getAttribute("aria-expanded") !== "true"));
  document.getElementById("nav-scrim").addEventListener("click", () => setMenu(false));
  document.getElementById("sidebar").addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      setMenu(false);
      menuBtn.focus();
    }
  });
}

async function renderCurrentView() {
  const container = document.getElementById("view-root");
  if (!container) return;
  container.innerHTML = `<p class="soft">Načítám…</p>`;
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
    container.innerHTML = notice("bad", `<div role="alert"><strong>Stránku se nepodařilo načíst.</strong> ${esc(err.message)}</div><button type="button" class="btn" id="view-retry">Zkusit znovu</button>`);
    container.querySelector("#view-retry").addEventListener("click", renderCurrentView);
  }
}

window.addEventListener("rm:unauthorized", () => {
  state.user = null;
  closeAllLayers();
  renderLogin("Přihlášení vypršelo. Přihlaste se prosím znovu.");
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
