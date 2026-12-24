export function esc(val) {
  if (val === null || val === undefined) return "";
  return String(val)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function safeUrl(url) {
  if (!url) return null;
  const trimmed = String(url).trim();
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return null;
}

export function renderHdLink(hdLink) {
  if (!hdLink) return "";
  const safe = safeUrl(hdLink);
  if (safe) {
    return `<a href="${esc(safe)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">${esc(hdLink)}</a>`;
  }
  return `<span class="mono small">${esc(hdLink)}</span>`;
}

export function statusBadge(status, label = null, isBlocker = false) {
  const labels = {
    passed: "Úspěšný",
    failed: "Neúspěšný",
    not_testable: "Nelze otestovat",
    pending: "Neprovedený",
    blind_waiting: "Čeká na 2. kontrolu",
    conflict: "Rozpor",
  };
  const cls = `badge badge-${status || "pending"}`;
  const txt = label || labels[status] || status;
  const blockerTag =
    status === "failed" && isBlocker ? ` <span class="badge badge-blocker">BLOKR</span>` : "";
  return `<span class="${cls}">${esc(txt)}</span>${blockerTag}`;
}

export function versionStatusBadge(status, label = null) {
  const labels = {
    open: "Otevřená",
    deployed: "Nasazená (uzamčená)",
    rejected: "Zamítnutá",
    withdrawn: "Stažená",
  };
  return `<span class="badge badge-status-${esc(status)}">${esc(label || labels[status] || status)}</span>`;
}

export function versionKindBadge(kind, number) {
  if (kind === "incremental") {
    return `<span class="badge badge-version-inc">Přírůstková v${esc(number)}</span>`;
  }
  return `<span class="badge badge-version">Hlavní v${esc(number)}</span>`;
}

export function toast(message, kind = "info") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.2s ease";
    setTimeout(() => el.remove(), 220);
  }, 3800);
}

export function openModal({ title, bodyHtml, footerHtml = "", large = false, locked = false, onMount = null }) {
  const root = document.getElementById("modal-root");
  if (!root) return () => {};

  const close = () => {
    root.innerHTML = "";
    document.removeEventListener("keydown", onKey);
  };
  const onKey = (e) => {
    if (e.key === "Escape" && !locked) close();
  };

  root.innerHTML = `
    <div class="overlay" data-overlay="1">
      <div class="modal ${large ? "modal-lg" : ""}" role="dialog" aria-modal="true">
        <div class="modal-header">
          <h2>${esc(title)}</h2>
          ${locked ? "" : `<button class="btn btn-ghost btn-sm" data-close="1" aria-label="Zavřít">✕</button>`}
        </div>
        <div class="modal-body">${bodyHtml}</div>
        ${footerHtml ? `<div class="modal-footer">${footerHtml}</div>` : ""}
      </div>
    </div>
  `;

  root.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", close));
  if (!locked) {
    const ov = root.querySelector("[data-overlay]");
    ov.addEventListener("click", (e) => {
      if (e.target === ov) close();
    });
    document.addEventListener("keydown", onKey);
  }
  if (typeof onMount === "function") {
    onMount(root, close);
  }
  return close;
}

export function openDrawer({ title, subtitle = "", bodyHtml, onMount = null }) {
  const root = document.getElementById("drawer-root");
  if (!root) return () => {};

  const close = () => {
    root.innerHTML = "";
    document.removeEventListener("keydown", onKey);
  };
  const onKey = (e) => {
    if (e.key === "Escape") close();
  };

  root.innerHTML = `
    <div class="drawer-overlay" data-drawer-ov="1">
      <aside class="drawer" role="dialog" aria-modal="true">
        <div class="modal-header">
          <div>
            <h2>${esc(title)}</h2>
            ${subtitle ? `<div class="small muted" style="margin-top:2px;">${esc(subtitle)}</div>` : ""}
          </div>
          <button class="btn btn-ghost btn-sm" data-drawer-close="1" aria-label="Zavřít">✕</button>
        </div>
        <div class="drawer-body">${bodyHtml}</div>
      </aside>
    </div>
  `;

  root.querySelector("[data-drawer-close]").addEventListener("click", close);
  const ov = root.querySelector("[data-drawer-ov]");
  ov.addEventListener("click", (e) => {
    if (e.target === ov) close();
  });
  document.addEventListener("keydown", onKey);

  if (typeof onMount === "function") {
    onMount(root, close);
  }
  return close;
}

export function openLightbox(src, alt = "Snímek obrazovky") {
  const root = document.getElementById("lightbox-root");
  if (!root) return;
  const close = () => {
    root.innerHTML = "";
    document.removeEventListener("keydown", onKey);
  };
  const onKey = (e) => {
    if (e.key === "Escape") close();
  };
  root.innerHTML = `<div class="lightbox"><img src="${esc(src)}" alt="${esc(alt)}" /></div>`;
  root.querySelector(".lightbox").addEventListener("click", close);
  document.addEventListener("keydown", onKey);
}

export function generatePassword(length = 16) {
  const lower = "abcdefghijkmnpqrstuvwxyz";
  const upper = "ABCDEFGHJKLMNPQRSTUVWXYZ";
  const digits = "23456789";
  const special = "!@#$%^&*-_";
  const all = lower + upper + digits + special;
  const arr = new Uint32Array(length);
  crypto.getRandomValues(arr);
  const chars = [
    lower[arr[0] % lower.length],
    upper[arr[1] % upper.length],
    digits[arr[2] % digits.length],
    special[arr[3] % special.length],
  ];
  for (let i = 4; i < length; i++) {
    chars.push(all[arr[i] % all.length]);
  }
  return chars.join("");
}

export function roleBadgesHtml(user) {
  const out = [];
  if (user.is_admin) out.push(`<span class="badge badge-version">Administrátor</span>`);
  if (user.is_tester) out.push(`<span class="badge badge-dc">Tester</span>`);
  if (user.is_supervisor) out.push(`<span class="badge badge-pending">Dohled</span>`);
  if (user.can_edit_confirmed_results) out.push(`<span class="badge badge-blind_waiting">Změna výsledků</span>`);
  return out.join(" ");
}

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function renderProgressBar(counts) {
  const total = counts.total || 0;
  if (total === 0) {
    return `<div class="progress-bar"></div>`;
  }
  const p = (counts.passed / total) * 100;
  const f = (counts.failed / total) * 100;
  const nt = (counts.not_testable / total) * 100;
  const pend = (counts.pending / total) * 100;
  return `
    <div class="progress-bar" title="Úspěšné: ${counts.passed}, Neúspěšné: ${counts.failed}, Nelze otestovat: ${counts.not_testable}, Neprovedené: ${counts.pending}">
      ${p > 0 ? `<div class="progress-seg passed" style="width:${p.toFixed(2)}%"></div>` : ""}
      ${f > 0 ? `<div class="progress-seg failed" style="width:${f.toFixed(2)}%"></div>` : ""}
      ${nt > 0 ? `<div class="progress-seg not_testable" style="width:${nt.toFixed(2)}%"></div>` : ""}
      ${pend > 0 ? `<div class="progress-seg pending" style="width:${pend.toFixed(2)}%"></div>` : ""}
    </div>
  `;
}

export function todayIsoDate() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function userOptionsHtml(users, selectedId = null, emptyLabel = "— Výchozí (dle matice) —") {
  const opts = [`<option value="">${esc(emptyLabel)}</option>`];
  for (const u of users) {
    const sel = selectedId !== null && Number(selectedId) === Number(u.id) ? " selected" : "";
    opts.push(`<option value="${u.id}"${sel}>${esc(u.full_name)} (${esc(u.username)})</option>`);
  }
  return opts.join("");
}

export function changeTypeLabel(t) {
  if (t === "result_edit") return "Změna potvrzeného výsledku";
  if (t === "blocker_reclassify") return "Překvalifikace blokru";
  if (t === "conflict_resolution") return "Rozhodnutí rozporu dvojí kontroly";
  return t;
}
