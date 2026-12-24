/* Sdílené komponenty rozhraní. Popis variant a pravidel: docs/design-system.md */

export function esc(val) {
  if (val === null || val === undefined) return "";
  return String(val)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** České skloňování po číslovce: plural(3, "test", "testy", "testů") → "3 testy" */
export function plural(n, one, few, many) {
  return `${n} ${pluralWord(n, one, few, many)}`;
}

export function pluralWord(n, one, few, many) {
  if (n === 1) return one;
  return n >= 2 && n <= 4 ? few : many;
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
    return `<a href="${esc(safe)}" target="_blank" rel="noopener noreferrer">${esc(hdLink)}</a>`;
  }
  return `<span>${esc(hdLink)}</span>`;
}

/* ── Políčko scénáře ───────────────────────────────────── */

const GLYPHS = {
  passed: `<path d="M2.5 8.5l3.7 4L13.5 3.5"/>`,
  failed: `<path d="M3.5 3.5l9 9"/><path d="M12.5 3.5l-9 9"/>`,
  not_testable: `<path d="M3 13L13 3"/>`,
  conflict: `<path d="M3 6h10"/><path d="M3 10.5h10"/><path d="M11 2.5l-6 11.5"/>`,
  blind_waiting: `<circle class="solid" cx="4.5" cy="8" r="2.6"/><circle cx="11.5" cy="8" r="2" stroke-width="1.4"/>`,
  pending: "",
};

const STATUS_LABELS = {
  passed: "Úspěšný",
  failed: "Neúspěšný",
  not_testable: "Nelze otestovat",
  pending: "Neprovedený",
  blind_waiting: "Čeká na 2. kontrolu",
  conflict: "Rozpor dvojí kontroly",
};

export function glyph(status) {
  return `<svg viewBox="0 0 16 16" aria-hidden="true">${GLYPHS[status] || ""}</svg>`;
}

function cellClass(status, { isBlocker = false, isOverdue = false, size = "" } = {}) {
  const kind = status === "failed" && isBlocker ? "blocker" : status || "pending";
  return `cell cell-${kind}${size ? ` cell-${size}` : ""}${isOverdue ? " is-overdue" : ""}`;
}

export function statusCell(status, opts = {}) {
  return `<span class="${cellClass(status, opts)}" aria-hidden="true">${glyph(status)}</span>`;
}

export function statusText(status, label = null, isBlocker = false) {
  const txt = label || STATUS_LABELS[status] || status;
  return status === "failed" && isBlocker ? `${txt}, blokr` : txt;
}

/** Políčko scénáře jako tlačítko, které otevře detail. */
export function scenarioCellButton(item, { dimmed = false } = {}) {
  const label = `${item.scenario_title}: ${statusText(item.effective_status, item.effective_status_label, item.effective_is_blocker)}${item.is_overdue ? ", po termínu" : ""}`;
  const cls = cellClass(item.effective_status, { isBlocker: item.effective_is_blocker, isOverdue: item.is_overdue });
  return `<button type="button" class="${cls}${dimmed ? " is-dimmed" : ""}" data-cell-vs="${item.id}" title="${esc(label)}" aria-label="${esc(label)}">${glyph(item.effective_status)}</button>`;
}

export function statusLabel(status, label = null, isBlocker = false) {
  return `<span class="status status-${esc(status)}">${statusCell(status, { isBlocker, size: "s" })}<span>${esc(statusText(status, label, isBlocker))}</span></span>`;
}

/** Souhrn počtů: políčko, číslo, popisek. Rozpory a 2. kontrola se počítají zvlášť. */
export function tallyList(counts, { compact = false } = {}) {
  const pending = counts.pending - (counts.conflicts || 0) - (counts.blind_waiting || 0);
  const parts = [
    ["passed", false, counts.passed, pluralWord(counts.passed, "úspěšný", "úspěšné", "úspěšných")],
    ["failed", true, counts.blockers, pluralWord(counts.blockers, "blokr", "blokry", "blokrů")],
    ["failed", false, counts.failed - counts.blockers, pluralWord(counts.failed - counts.blockers, "neúspěšný", "neúspěšné", "neúspěšných")],
    ["conflict", false, counts.conflicts || 0, pluralWord(counts.conflicts || 0, "rozpor", "rozpory", "rozporů")],
    ["blind_waiting", false, counts.blind_waiting || 0, "čeká na 2. kontrolu"],
    ["pending", false, pending, pluralWord(pending, "neprovedený", "neprovedené", "neprovedených")],
    ["not_testable", false, counts.not_testable, "nelze otestovat"],
  ].filter(([, , n]) => n > 0);
  return `<ul class="tally ${compact ? "tally-s" : ""}">${parts
    .map(
      ([st, blk, n, lbl]) =>
        `<li title="${esc(`${n} ${lbl}`)}">${statusCell(st, { isBlocker: blk, size: "s" })}<span><b>${n}</b> <span class="${compact ? "visually-hidden" : ""}">${esc(lbl)}</span></span></li>`
    )
    .join("")}</ul>`;
}

/* ── Drobné prvky ──────────────────────────────────────── */

export function tag(text, tone = "") {
  return `<span class="tag ${tone ? `tag-${tone}` : ""}">${esc(text)}</span>`;
}

export function versionTag(kind, number) {
  return kind === "incremental" ? tag(`Přírůstková ${number}`) : tag(`Hlavní ${number}`, "strong");
}

export function versionName(kind, number) {
  return `${kind === "incremental" ? "Přírůstková" : "Hlavní"} verze ${number}`;
}

export function versionStatusTag(status, label) {
  const tones = { open: "", deployed: "ok", rejected: "bad", withdrawn: "" };
  return tag(label || status, tones[status] || "");
}

export function notice(tone, html) {
  return `<div class="notice ${tone ? `notice-${tone}` : ""}">${html}</div>`;
}

export function errorNotice(message) {
  return `<div class="notice notice-bad" role="alert">${esc(message)}</div>`;
}

/** Chyba přímo u pole. Zmizí, jakmile uživatel hodnotu změní. */
export function fieldError(input, message) {
  const field = input.closest(".field");
  const clear = () => {
    field.querySelector(".field-error")?.remove();
    input.removeAttribute("aria-invalid");
  };
  clear();
  const el = document.createElement("div");
  el.className = "field-error";
  el.setAttribute("role", "alert");
  el.textContent = message;
  input.after(el);
  input.setAttribute("aria-invalid", "true");
  input.addEventListener("input", clear, { once: true });
  input.focus();
}

export function facts(pairs) {
  return `<dl class="facts">${pairs
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`)
    .join("")}</dl>`;
}

export function instructions(item) {
  return `
    <div class="instructions">
      ${item.scenario_description ? `<p>${esc(item.scenario_description)}</p>` : ""}
      <div><h4>Postup</h4><div class="pre">${esc(item.scenario_steps || "Postup není popsaný.")}</div></div>
      <div><h4>Očekávaný výsledek</h4><div class="pre">${esc(item.scenario_expected_result || "Očekávaný výsledek není popsaný.")}</div></div>
    </div>`;
}

export function roleTags(user) {
  const out = [];
  if (user.is_admin) out.push(tag("Administrátor", "strong"));
  if (user.is_tester) out.push(tag("Tester"));
  if (user.is_supervisor) out.push(tag("Dohled"));
  if (user.can_edit_confirmed_results) out.push(tag("Smí měnit výsledky"));
  return out.join(" ");
}

export function brandMark() {
  return `<svg class="brand-mark" viewBox="0 0 34 34" aria-hidden="true"><rect x="4" y="6" width="24" height="24" rx="3"/><path d="M10 17.5l6 6.5L31 5"/></svg>`;
}

export function toast(message, kind = "info") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  root.replaceChildren(); // platí jen poslední hláška
  const el = document.createElement("div");
  el.className = "toast";
  if (kind === "err") el.setAttribute("role", "alert");
  const mark = kind === "ok" ? statusCell("passed", { size: "s" }) : kind === "err" ? statusCell("failed", { size: "s", isBlocker: true }) : "";
  el.innerHTML = `${mark}<span>${esc(message)}</span>`;
  root.appendChild(el);
  // Chybu je potřeba stihnout přečíst a opravit, proto zůstává déle.
  setTimeout(() => el.remove(), kind === "ok" ? 4000 : 9000);
}

/* ── Vrstvy: dialog, boční panel, náhled obrázku ───────── */

const layers = [];
const FOCUSABLE = "a[href], button:not(:disabled), input:not(:disabled):not([hidden]), select:not(:disabled), textarea:not(:disabled), summary, [tabindex='0']";

document.addEventListener("keydown", (e) => {
  const top = layers[layers.length - 1];
  if (!top) return;
  if (e.key === "Escape" && !top.locked) {
    e.preventDefault();
    top.close();
  } else if (e.key === "Tab") {
    const items = Array.from(top.el.querySelectorAll(FOCUSABLE)).filter((x) => x.offsetParent !== null);
    if (items.length === 0) {
      e.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const inside = top.el.contains(document.activeElement);
    if (e.shiftKey && (!inside || document.activeElement === first || document.activeElement === top.focusEl)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (!inside || document.activeElement === last)) {
      e.preventDefault();
      first.focus();
    }
  }
});

function openLayer(rootId, html, { locked = false } = {}) {
  const root = document.getElementById(rootId);
  const previous = layers.findIndex((l) => l.root === root);
  let opener = document.activeElement;
  if (previous !== -1) opener = layers.splice(previous, 1)[0].opener;

  root.innerHTML = html;
  const el = root.firstElementChild;
  const layer = {
    root,
    el,
    locked,
    opener,
    focusEl: el.querySelector("[role='dialog']") || el,
    close() {
      const i = layers.indexOf(layer);
      if (i === -1) return;
      layers.splice(i, 1);
      root.innerHTML = "";
      if (opener && opener.isConnected) opener.focus();
    },
  };
  layers.push(layer);

  if (!locked) {
    el.addEventListener("mousedown", (e) => {
      if (e.target === el) {
        e.preventDefault();
        layer.close();
      }
    });
  }
  root.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", layer.close));
  return layer;
}

export function closeAllLayers() {
  while (layers.length) layers[layers.length - 1].close();
}

const CLOSE_BTN = `<button type="button" class="btn btn-quiet btn-icon" data-close="1" aria-label="Zavřít"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13"/></svg></button>`;

export function openModal({ title, bodyHtml, footerHtml = "", large = false, locked = false, onMount = null }) {
  const layer = openLayer(
    "modal-root",
    `<div class="overlay">
      <div class="dialog ${large ? "dialog-l" : ""}" role="dialog" aria-modal="true" aria-labelledby="modal-title" tabindex="-1">
        <div class="dialog-head">
          <h2 id="modal-title">${esc(title)}</h2>
          ${locked ? "" : CLOSE_BTN}
        </div>
        <div class="dialog-body">${bodyHtml}</div>
        ${footerHtml ? `<div class="dialog-foot">${footerHtml}</div>` : ""}
      </div>
    </div>`,
    { locked }
  );
  if (typeof onMount === "function") onMount(layer.root, layer.close);
  const firstField = layer.el.querySelector(".dialog-body .input, .dialog-body .select, .dialog-body .textarea");
  (firstField || layer.focusEl).focus();
  return layer.close;
}

export function openDrawer({ title, subtitle = "", bodyHtml, onMount = null }) {
  const layer = openLayer(
    "drawer-root",
    `<div class="overlay overlay-side">
      <div class="dialog dialog-side" role="dialog" aria-modal="true" aria-labelledby="drawer-title" tabindex="-1">
        <div class="dialog-head">
          <div>
            <h2 id="drawer-title">${esc(title)}</h2>
            ${subtitle ? `<p class="soft">${esc(subtitle)}</p>` : ""}
          </div>
          ${CLOSE_BTN}
        </div>
        <div class="dialog-body">${bodyHtml}</div>
      </div>
    </div>`
  );
  if (typeof onMount === "function") onMount(layer.root, layer.close);
  layer.focusEl.focus();
  return layer.close;
}

export function openLightbox(src, alt = "Snímek obrazovky") {
  const layer = openLayer(
    "lightbox-root",
    `<div class="overlay lightbox" role="dialog" aria-modal="true" aria-label="${esc(alt)}" tabindex="-1"><img src="${esc(src)}" alt="${esc(alt)}" /></div>`
  );
  layer.el.addEventListener("click", layer.close);
  layer.el.focus();
}

/** Překreslí část stránky a vrátí fokus na stejný ovládací prvek, aby šla aplikace ovládat klávesnicí. */
export async function keepFocus(container, render) {
  const el = document.activeElement;
  let selector = null;
  if (el && container.contains(el)) {
    if (el.id) selector = `#${CSS.escape(el.id)}`;
    else {
      const attr = Array.from(el.attributes).find((a) => a.name.startsWith("data-"));
      if (attr) selector = `[${attr.name}="${CSS.escape(attr.value)}"]`;
    }
  }
  await render();
  if (selector && document.activeElement === document.body) {
    const next = container.querySelector(selector);
    if (next) next.focus({ preventScroll: true });
  }
}

/* ── Hesla ─────────────────────────────────────────────── */

export const MIN_PASSWORD = 12;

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

/** Průběžná nápověda k délce hesla. Vrací funkci pro ruční přepočet (např. po vygenerování). */
export function bindPasswordHint(input, hint) {
  const sync = () => {
    const missing = MIN_PASSWORD - input.value.length;
    hint.classList.toggle("is-ok", missing <= 0);
    hint.classList.toggle("is-wait", missing > 0 && input.value.length > 0);
    hint.textContent =
      input.value.length === 0
        ? `Nejméně ${MIN_PASSWORD} znaků.`
        : missing > 0
          ? `Chybí ještě ${plural(missing, "znak", "znaky", "znaků")}.`
          : "Délka hesla stačí.";
  };
  input.addEventListener("input", sync);
  sync();
  return sync;
}

/* ── Ostatní ───────────────────────────────────────────── */

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace(".", ",")} kB`;
  return `${(bytes / (1024 * 1024)).toFixed(2).replace(".", ",")} MB`;
}

export function todayIsoDate() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function userOptionsHtml(users, selectedId = null, emptyLabel = "Nikdo") {
  const opts = [`<option value="">${esc(emptyLabel)}</option>`];
  for (const u of users) {
    const sel = selectedId !== null && Number(selectedId) === Number(u.id) ? " selected" : "";
    opts.push(`<option value="${u.id}"${sel}>${esc(u.full_name)} (${esc(u.username)})</option>`);
  }
  return opts.join("");
}

export function changeTypeLabel(t) {
  if (t === "result_edit") return "Změna výsledku";
  if (t === "blocker_reclassify") return "Změna závažnosti";
  if (t === "conflict_resolution") return "Rozhodnutí rozporu";
  return t;
}
