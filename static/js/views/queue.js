import { api } from "../api.js";
import {
  esc,
  fieldError,
  glyph,
  instructions,
  keepFocus,
  openLightbox,
  plural,
  renderHdLink,
  statusCell,
  statusLabel,
  tag,
  toast,
  versionTag,
} from "../ui.js";
import { openScenarioDrawer } from "./dashboard.js";

const IMAGE_TYPES = "image/png,image/jpeg,image/webp,image/gif";

const queueState = {
  tab: "pending", // 'pending' | 'conflicts' | 'completed'
  stagedFiles: new Map(), // vsId -> File[]
  openFailPanels: new Set(),
  openSteps: new Set(),
  drafts: new Map(), // id pole -> rozepsaná hodnota; přežije překreslení fronty
};

function getStaged(vsId) {
  if (!queueState.stagedFiles.has(vsId)) {
    queueState.stagedFiles.set(vsId, []);
  }
  return queueState.stagedFiles.get(vsId);
}

function clearDrafts(vsId) {
  for (const key of [...queueState.drafts.keys()]) {
    if (key.endsWith(`-${vsId}`)) queueState.drafts.delete(key);
  }
  queueState.openFailPanels.delete(vsId);
  queueState.openSteps.delete(vsId);
}

/** Zapamatuje si rozepsané hodnoty, aby je uložení jiného testu nesmazalo. */
function bindDrafts(container) {
  container.querySelectorAll("[data-draft]").forEach((el) => {
    const isCheck = el.type === "checkbox";
    if (queueState.drafts.has(el.id)) {
      if (isCheck) el.checked = queueState.drafts.get(el.id);
      else el.value = queueState.drafts.get(el.id);
    }
    el.addEventListener(isCheck || el.tagName === "SELECT" ? "change" : "input", () => {
      queueState.drafts.set(el.id, isCheck ? el.checked : el.value);
    });
  });
}

function renderStagedThumbs(container, vsId) {
  const box = container.querySelector(`#staged-thumbs-${vsId}`);
  if (!box) return;
  box.innerHTML = getStaged(vsId)
    .map(
      (f, idx) => `
      <div class="thumb" title="${esc(f.name)}">
        <img src="${URL.createObjectURL(f)}" alt="${esc(f.name)}" />
        <button type="button" class="thumb-remove" data-rm-staged="${idx}" aria-label="Odebrat snímek ${esc(f.name)}">×</button>
      </div>`
    )
    .join("");
  box.querySelectorAll("[data-rm-staged]").forEach((btn) => {
    btn.addEventListener("click", () => {
      getStaged(vsId).splice(Number(btn.dataset.rmStaged), 1);
      renderStagedThumbs(container, vsId);
    });
  });
}

async function uploadStagedForExecution(vsId, executionId) {
  let failures = 0;
  for (const f of getStaged(vsId)) {
    try {
      await api.upload(`/api/executions/${executionId}/attachments`, f);
    } catch {
      failures++;
    }
  }
  queueState.stagedFiles.delete(vsId);
  return failures;
}

function reportSaved(message, failedUploads) {
  if (failedUploads > 0) {
    toast(
      `Výsledek je uložený, ale ${plural(failedUploads, "snímek se nepodařilo", "snímky se nepodařilo", "snímků se nepodařilo")} nahrát. Přiložte je znovu v záložce Dokončené.`,
      "err"
    );
  } else {
    toast(message, "ok");
  }
}

/** Po uložení se políčko u scénáře vyplní tahem propisky, teprve pak karta zmizí z fronty. */
async function drawResult(container, vsId, status, isBlocker = false) {
  const cell = container.querySelector(`[data-test-cell="${vsId}"]`);
  if (!cell) return;
  cell.className = `cell cell-l cell-${status === "failed" && isBlocker ? "blocker" : status} is-drawing`;
  cell.innerHTML = glyph(status);
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    await new Promise((resolve) => setTimeout(resolve, 550));
  }
}

function pendingTestHtml(it) {
  return `
    <article class="test" data-vs-card="${it.id}" aria-labelledby="test-title-${it.id}">
      <span class="cell cell-l cell-pending ${it.is_overdue ? "is-overdue" : ""}" data-test-cell="${it.id}" aria-hidden="true"></span>
      <div>
        <h3 class="test-title" id="test-title-${it.id}">${esc(it.scenario_title)}</h3>
        <div class="row small soft">
          ${versionTag(it.version_kind, it.version_number)}
          ${it.is_overdue ? tag(`Po termínu o ${it.overdue_hours} h`, "wait") : `<span>Termín ${esc(it.version_due_at_cz)}</span>`}
        </div>
      </div>
      <div class="test-body">
        ${
          it.double_check_enabled
            ? `<p class="soft">Dvojí slepá kontrola: testujete nezávisle na druhém testerovi.${it.is_blind_hidden ? " Ten už má hotovo, jeho výsledek uvidíte, až uložíte svůj." : ""}</p>`
            : ""
        }
        <details class="procedure" data-steps="${it.id}" ${queueState.openSteps.has(it.id) ? "open" : ""}>
          <summary>Postup testu</summary>
          ${instructions(it)}
        </details>

        <div class="test-inputs">
          <div class="field">
            <label for="note-${it.id}">Poznámka (nepovinná)</label>
            <input class="input" id="note-${it.id}" data-draft autocomplete="off" />
            <div class="field-hint">Nepište údaje skutečných pacientů.</div>
          </div>
          <div class="field">
            <span class="field-label" id="shots-${it.id}">Snímky obrazovky (nepovinné)</span>
            <label class="dropzone" data-paste-zone="${it.id}">
              <span>Vyberte, přetáhněte nebo vložte Ctrl+V</span>
              <input class="visually-hidden" type="file" accept="${IMAGE_TYPES}" multiple aria-labelledby="shots-${it.id}" />
            </label>
            <div class="thumbs" id="staged-thumbs-${it.id}"></div>
          </div>
        </div>

        <div class="result-bar" role="group" aria-label="Výsledek testu">
          <button type="button" class="btn btn-ok" data-quick-exec="${it.id}:passed">${glyph("passed")}Úspěšný</button>
          <button type="button" class="btn btn-bad-outline" data-toggle-fail="${it.id}" aria-expanded="${queueState.openFailPanels.has(it.id)}" aria-controls="fail-panel-${it.id}">${glyph("failed")}Neúspěšný…</button>
          <button type="button" class="btn" data-quick-exec="${it.id}:not_testable">${glyph("not_testable")}Nelze otestovat</button>
          <span class="field-hint">Uloží se hned, s vaším jménem a časem.</span>
        </div>

        <form class="fail-form" id="fail-panel-${it.id}" data-submit-fail="${it.id}" ${queueState.openFailPanels.has(it.id) ? "" : "hidden"} novalidate>
          <div class="field">
            <label for="hd-${it.id}">Požadavek v helpdesku</label>
            <input class="input" id="hd-${it.id}" type="url" inputmode="url" data-draft placeholder="https://helpdesk…/pozadavek/1234" autocomplete="off" aria-describedby="hd-hint-${it.id}" />
            <div class="field-hint" id="hd-hint-${it.id}">Povinné. Chybu nejdřív nahlaste v helpdesku a sem vložte celý odkaz včetně https://.</div>
          </div>
          <label class="check">
            <input type="checkbox" id="blk-${it.id}" data-draft />
            <span><strong>Blokr:</strong> s touto chybou nejde verzi nasadit</span>
          </label>
          <div class="row">
            <button type="submit" class="btn btn-bad">Uložit neúspěšný test</button>
            <button type="button" class="btn" data-cancel-fail="${it.id}">Zrušit</button>
          </div>
        </form>
      </div>
    </article>
  `;
}

function pendingTabHtml(groups) {
  if (groups.length === 0) {
    return `
      <div class="sheet empty">
        <h2>Máte hotovo</h2>
        <p class="soft">Žádný test na vás nečeká. Nové testy se objeví, až administrátor založí další verzi.</p>
      </div>
    `;
  }
  return groups
    .map(
      (g) => `
      <section class="stack-s">
        <h2>${esc(g.group_name)}</h2>
        <div class="sheet">${g.items.map((it) => pendingTestHtml(it)).join("")}</div>
      </section>`
    )
    .join("");
}

function conflictHtml(it) {
  return `
    <article class="test" aria-labelledby="conf-title-${it.id}">
      ${statusCell("conflict", { size: "l" })}
      <div>
        <h3 class="test-title" id="conf-title-${it.id}">${esc(it.scenario_title)}</h3>
        <div class="row small soft">
          ${versionTag(it.version_kind, it.version_number)}
          <span>${esc(it.group_name)}</span>
          <button type="button" class="btn btn-quiet btn-s" data-open-detail="${it.id}">Zobrazit detail</button>
        </div>
      </div>
      <div class="test-body">
        <div class="records">
          ${it.executions
            .map(
              (ex) => `
              <div class="record">
                <div class="row row-between">
                  <strong>${esc(ex.executed_by ? ex.executed_by.full_name : "Neznámý uživatel")}</strong>
                  ${statusLabel(ex.result, ex.result_label, ex.is_blocker)}
                </div>
                <div class="small soft">${ex.slot}. kontrola, ${esc(ex.executed_at_cz)}</div>
                ${ex.hd_link ? `<div>${renderHdLink(ex.hd_link)}</div>` : ""}
                <div class="pre ${ex.note ? "" : "soft"}">${esc(ex.note || "Bez poznámky")}</div>
                ${
                  ex.attachments && ex.attachments.length
                    ? `<div class="thumbs">${ex.attachments
                        .map((a) => `<div class="thumb"><button type="button" class="thumb-open" data-lightbox="${esc(a.url)}" data-alt="${esc(a.original_filename)}"><img src="${esc(a.url)}" alt="Zvětšit snímek ${esc(a.original_filename)}" /></button></div>`)
                        .join("")}</div>`
                    : ""
                }
              </div>`
            )
            .join("")}
        </div>
        <form class="decision" data-resolve-conflict="${it.id}" novalidate>
          <div class="form-grid">
            <div class="field">
              <label for="conf-res-${it.id}">Který výsledek platí?</label>
              <select class="select" id="conf-res-${it.id}" data-conf-sel="${it.id}" data-draft>
                <option value="">Vyberte výsledek</option>
                <option value="passed">Úspěšný</option>
                <option value="failed">Neúspěšný</option>
                <option value="not_testable">Nelze otestovat</option>
              </select>
            </div>
            <div class="field" id="conf-hd-wrap-${it.id}" hidden>
              <label for="conf-hd-${it.id}">Požadavek v helpdesku</label>
              <input class="input" id="conf-hd-${it.id}" type="url" inputmode="url" data-draft placeholder="https://helpdesk…/pozadavek/1234" autocomplete="off" />
            </div>
          </div>
          <label class="check" id="conf-blk-wrap-${it.id}" hidden>
            <input type="checkbox" id="conf-blk-${it.id}" data-draft />
            <span><strong>Blokr:</strong> s touto chybou nejde verzi nasadit</span>
          </label>
          <div class="field">
            <label for="conf-note-${it.id}">Zdůvodnění (nepovinné)</label>
            <textarea class="textarea" id="conf-note-${it.id}" data-draft></textarea>
            <div class="field-hint">Objeví se u testu i v PDF reportu.</div>
          </div>
          <div class="row">
            <button type="submit" class="btn btn-primary">Uložit rozhodnutí</button>
          </div>
        </form>
      </div>
    </article>
  `;
}

function conflictsTabHtml(conflicts) {
  if (conflicts.length === 0) {
    return `
      <div class="sheet empty">
        <h2>Žádný rozpor nečeká na vaše rozhodnutí</h2>
        <p class="soft measure">Rozpor vznikne, když při dvojí slepé kontrole dojdou testeři k různým výsledkům.</p>
      </div>
    `;
  }
  return `<div class="sheet">${conflicts.map(conflictHtml).join("")}</div>`;
}

function completedTabHtml(items, ctx) {
  if (items.length === 0) {
    return `
      <div class="sheet empty">
        <h2>Zatím nemáte dokončený žádný test</h2>
        <p class="soft">Otestované scénáře z otevřených verzí najdete tady.</p>
      </div>
    `;
  }
  return `
    <div class="sheet">
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Scénář</th><th>Verze</th><th>Výsledek</th><th>Provedeno</th></tr></thead>
          <tbody>
            ${items
              .map((it) => {
                const own = it.executions.find((e) => e.executed_by && e.executed_by.id === ctx.user.id);
                const waiting = it.is_blind_hidden && own;
                const at = own ? own.executed_at_cz : it.executions[0] ? it.executions[0].executed_at_cz : "";
                return `
                  <tr>
                    <td>
                      <button type="button" class="link-btn" data-open-detail="${it.id}">${esc(it.scenario_title)}</button>
                      <div class="small soft">${esc(it.group_name)}</div>
                    </td>
                    <td>${versionTag(it.version_kind, it.version_number)}</td>
                    <td class="col-result">${
                      waiting
                        ? `${statusLabel(own.result, own.result_label, own.is_blocker)}<div class="small soft">Čeká na 2. kontrolu</div>`
                        : statusLabel(it.effective_status, it.effective_status_label, it.effective_is_blocker)
                    }</td>
                    <td class="nowrap" data-label="Provedeno">${esc(at)}</td>
                  </tr>
                `;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

export async function renderQueue(container, ctx) {
  const data = await api.get("/api/queue");
  const { pending_groups, pending_conflicts, completed_items, counts } = data;

  if (queueState.tab === "conflicts" && pending_conflicts.length === 0) {
    queueState.tab = "pending";
  }

  const tabs = [
    ["pending", "Čekají na vás", counts.pending, ""],
    ["conflicts", "Rozpory", counts.conflicts, counts.conflicts > 0 ? "count-bad" : ""],
    ["completed", "Dokončené", counts.completed, ""],
  ];

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Moje testy</h1>
        <p>Scénáře z otevřených verzí, které testujete vy nebo vaše skupina.</p>
      </div>
      <button type="button" class="btn btn-quiet" id="queue-refresh">Obnovit</button>
    </div>

    <div class="tabs" role="tablist" aria-label="Moje testy">
      ${tabs
        .map(
          ([id, label, n, cls]) => `
          <button type="button" class="tab" role="tab" id="tab-${id}" data-tab="${id}" aria-selected="${queueState.tab === id}" aria-controls="queue-panel" tabindex="${queueState.tab === id ? 0 : -1}">
            ${esc(label)} <span class="count ${cls}">${n}</span>
          </button>`
        )
        .join("")}
    </div>

    <div class="stack" id="queue-panel" role="tabpanel" aria-labelledby="tab-${queueState.tab}">
      ${
        queueState.tab === "pending"
          ? pendingTabHtml(pending_groups)
          : queueState.tab === "conflicts"
            ? conflictsTabHtml(pending_conflicts)
            : completedTabHtml(completed_items, ctx)
      }
    </div>
  `;

  const rerender = () => keepFocus(container, () => renderQueue(container, ctx));

  bindDrafts(container);

  container.querySelector("#queue-refresh").addEventListener("click", async () => {
    await ctx.refreshBadges();
    await rerender();
  });

  const tabButtons = Array.from(container.querySelectorAll("[data-tab]"));
  const selectTab = (id) => {
    queueState.tab = id;
    return renderQueue(container, ctx).then(() => container.querySelector(`[data-tab="${queueState.tab}"]`).focus());
  };
  tabButtons.forEach((btn, i) => {
    btn.addEventListener("click", () => selectTab(btn.dataset.tab));
    btn.addEventListener("keydown", (e) => {
      const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (step) selectTab(tabButtons[(i + step + tabButtons.length) % tabButtons.length].dataset.tab);
    });
  });

  container.querySelectorAll("[data-steps]").forEach((el) => {
    el.addEventListener("toggle", () => {
      const id = Number(el.dataset.steps);
      if (el.open) queueState.openSteps.add(id);
      else queueState.openSteps.delete(id);
    });
  });

  const setFailOpen = (id, open) => {
    if (open) queueState.openFailPanels.add(id);
    else queueState.openFailPanels.delete(id);
    const toggle = container.querySelector(`[data-toggle-fail="${id}"]`);
    toggle.setAttribute("aria-expanded", String(open));
    container.querySelector(`#fail-panel-${id}`).hidden = !open;
    (open ? container.querySelector(`#hd-${id}`) : toggle).focus();
  };
  container.querySelectorAll("[data-toggle-fail]").forEach((btn) => {
    btn.addEventListener("click", () => setFailOpen(Number(btn.dataset.toggleFail), btn.getAttribute("aria-expanded") !== "true"));
  });
  container.querySelectorAll("[data-cancel-fail]").forEach((btn) => {
    btn.addEventListener("click", () => setFailOpen(Number(btn.dataset.cancelFail), false));
  });

  // Snímky obrazovky: výběr, přetažení, Ctrl+V kdekoli v kartě testu
  const addFiles = (vsId, fileList) => {
    const arr = getStaged(vsId);
    for (const f of fileList) {
      if (f.type && f.type.startsWith("image/")) {
        arr.push(f);
      } else {
        toast(`Soubor ${f.name} není obrázek. Přiložit jde PNG, JPEG, WEBP nebo GIF.`, "err");
      }
    }
    renderStagedThumbs(container, vsId);
  };

  container.querySelectorAll("[data-paste-zone]").forEach((zone) => {
    const vsId = Number(zone.dataset.pasteZone);
    const inp = zone.querySelector("input[type='file']");
    renderStagedThumbs(container, vsId);

    inp.addEventListener("change", () => {
      addFiles(vsId, inp.files);
      inp.value = "";
    });
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("is-over");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("is-over"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("is-over");
      if (e.dataTransfer && e.dataTransfer.files) addFiles(vsId, e.dataTransfer.files);
    });
  });

  container.querySelectorAll("[data-vs-card]").forEach((card) => {
    const vsId = Number(card.dataset.vsCard);
    card.addEventListener("paste", (e) => {
      const items = (e.clipboardData && e.clipboardData.items) || [];
      const imgs = [];
      for (const item of items) {
        if (item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) {
            imgs.push(new File([f], `snimek-${Date.now()}.png`, { type: f.type }));
          }
        }
      }
      if (imgs.length > 0) {
        e.preventDefault();
        addFiles(vsId, imgs);
      }
    });
  });

  const saveResult = async (vsId, payload, buttons, message) => {
    buttons.forEach((b) => (b.disabled = true));
    try {
      const res = await api.post(`/api/version-scenarios/${vsId}/execute`, {
        note: container.querySelector(`#note-${vsId}`).value,
        ...payload,
      });
      const failedUploads = await uploadStagedForExecution(vsId, res.execution_id);
      clearDrafts(vsId);
      await drawResult(container, vsId, payload.result, payload.is_blocker);
      reportSaved(message, failedUploads);
      await ctx.refreshBadges();
      await renderQueue(container, ctx);
      container.querySelector(`[data-tab="${queueState.tab}"]`).focus({ preventScroll: true });
    } catch (err) {
      buttons.forEach((b) => (b.disabled = false));
      toast(err.message, "err");
    }
  };
  const cardButtons = (vsId) => Array.from(container.querySelectorAll(`[data-vs-card="${vsId}"] .btn`));

  container.querySelectorAll("[data-quick-exec]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [idStr, result] = btn.dataset.quickExec.split(":");
      const vsId = Number(idStr);
      saveResult(
        vsId,
        { result, hd_link: null, is_blocker: false },
        cardButtons(vsId),
        result === "passed" ? "Uloženo: úspěšný test." : "Uloženo: nelze otestovat."
      );
    });
  });

  container.querySelectorAll("[data-submit-fail]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const vsId = Number(form.dataset.submitFail);
      const hdInput = container.querySelector(`#hd-${vsId}`);
      const isBlocker = container.querySelector(`#blk-${vsId}`).checked;
      if (!hdInput.value.trim()) {
        fieldError(hdInput, "Doplňte požadavek v helpdesku. Bez něj nejde neúspěšný test uložit.");
        return;
      }
      saveResult(
        vsId,
        { result: "failed", hd_link: hdInput.value.trim(), is_blocker: isBlocker },
        cardButtons(vsId),
        isBlocker ? "Uloženo: neúspěšný test, blokr." : "Uloženo: neúspěšný test."
      );
    });
  });

  // Rozhodnutí rozporu
  container.querySelectorAll("[data-conf-sel]").forEach((sel) => {
    const sync = () => {
      const isFail = sel.value === "failed";
      container.querySelector(`#conf-hd-wrap-${sel.dataset.confSel}`).hidden = !isFail;
      container.querySelector(`#conf-blk-wrap-${sel.dataset.confSel}`).hidden = !isFail;
    };
    sel.addEventListener("change", sync);
    sync();
  });

  container.querySelectorAll("[data-resolve-conflict]").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const vsId = Number(form.dataset.resolveConflict);
      const sel = container.querySelector(`#conf-res-${vsId}`);
      const hdInput = container.querySelector(`#conf-hd-${vsId}`);
      const result = sel.value;
      const hd = hdInput.value.trim();
      const note = container.querySelector(`#conf-note-${vsId}`).value;
      if (!result) {
        fieldError(sel, "Vyberte, který výsledek platí.");
        return;
      }
      if (result === "failed" && !hd) {
        fieldError(hdInput, "Doplňte požadavek v helpdesku. Bez něj nejde neúspěšný test uložit.");
        return;
      }
      const btn = form.querySelector("[type='submit']");
      btn.disabled = true;
      try {
        await api.post(`/api/version-scenarios/${vsId}/resolve-conflict`, {
          result,
          hd_link: hd || null,
          is_blocker: result === "failed" ? container.querySelector(`#conf-blk-${vsId}`).checked : false,
          note,
          reason: note,
        });
        clearDrafts(vsId);
        toast("Rozpor je rozhodnutý.", "ok");
        await ctx.refreshBadges();
        await renderQueue(container, ctx);
      } catch (err) {
        btn.disabled = false;
        toast(err.message, "err");
      }
    });
  });

  container.querySelectorAll("[data-lightbox]").forEach((b) => {
    b.addEventListener("click", () => openLightbox(b.dataset.lightbox, b.dataset.alt));
  });

  container.querySelectorAll("[data-open-detail]").forEach((el) => {
    el.addEventListener("click", async () => {
      try {
        await openScenarioDrawer(Number(el.dataset.openDetail), ctx, rerender);
      } catch (err) {
        toast(err.message, "err");
      }
    });
  });
}
