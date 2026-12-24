import { api } from "../api.js";
import {
  esc,
  openLightbox,
  renderHdLink,
  statusBadge,
  toast,
  versionKindBadge,
} from "../ui.js";
import { openScenarioDrawer } from "./dashboard.js";

const queueState = {
  tab: "pending", // 'pending' | 'conflicts' | 'completed'
  stagedFiles: new Map(), // vsId -> File[]
  openFailPanels: new Set(),
  openSteps: new Set(),
};

function getStaged(vsId) {
  if (!queueState.stagedFiles.has(vsId)) {
    queueState.stagedFiles.set(vsId, []);
  }
  return queueState.stagedFiles.get(vsId);
}

function renderStagedThumbs(container, vsId) {
  const box = container.querySelector(`#staged-thumbs-${vsId}`);
  if (!box) return;
  const files = getStaged(vsId);
  if (files.length === 0) {
    box.innerHTML = "";
    return;
  }
  box.innerHTML = files
    .map(
      (f, idx) => `
      <div class="thumb-item" title="${esc(f.name)}">
        <img src="${URL.createObjectURL(f)}" alt="${esc(f.name)}" />
        <button class="thumb-remove" type="button" data-rm-staged="${vsId}:${idx}" title="Odebrat">×</button>
      </div>`
    )
    .join("");
  box.querySelectorAll("[data-rm-staged]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const [idStr, idxStr] = btn.dataset.rmStaged.split(":");
      const arr = getStaged(Number(idStr));
      arr.splice(Number(idxStr), 1);
      renderStagedThumbs(container, Number(idStr));
    });
  });
}

async function uploadStagedForExecution(vsId, executionId) {
  const files = getStaged(vsId);
  let failures = 0;
  for (const f of files) {
    try {
      await api.upload(`/api/executions/${executionId}/attachments`, f);
    } catch {
      failures++;
    }
  }
  queueState.stagedFiles.delete(vsId);
  return failures;
}

export async function renderQueue(container, ctx) {
  const data = await api.get("/api/queue");
  const { pending_groups, pending_conflicts, completed_items, counts } = data;

  if (queueState.tab === "conflicts" && pending_conflicts.length === 0) {
    queueState.tab = "pending";
  }

  const renderPendingTab = () => {
    if (pending_groups.length === 0) {
      return `
        <div class="card empty-state">
          <h3>Ve vaší frontě nejsou žádné čekající scénáře</h3>
          <p class="small">Všechny testy přiřazené vašim skupinám v otevřených verzích jsou dokončené.</p>
        </div>
      `;
    }

    return pending_groups
      .map(
        (g) => `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div style="display:flex; align-items:center; gap:8px; padding-top:4px;">
            <h2>${esc(g.group_name)}</h2>
            <span class="badge badge-pending">${g.items.length} čeká</span>
          </div>
          ${g.items
            .map((it) => {
              const showSteps = queueState.openSteps.has(it.id);
              const showFail = queueState.openFailPanels.has(it.id);
              return `
                <article class="queue-card ${it.is_overdue ? "is-overdue" : ""}" data-vs-card="${it.id}">
                  <div class="queue-card-head">
                    <div>
                      <div class="queue-badges">
                        ${versionKindBadge(it.version_kind, it.version_number)}
                        ${it.is_overdue ? `<span class="badge badge-overdue">Po termínu (+${it.overdue_hours} h)</span>` : `<span class="badge badge-not_testable num">Termín: ${esc(it.version_due_at_cz)}</span>`}
                        ${it.double_check_enabled ? `<span class="badge badge-dc">Dvojí slepá kontrola · slot ${it.viewer_execute_slot}/2</span>` : ""}
                      </div>
                      <div class="queue-card-title">${esc(it.scenario_title)}</div>
                      ${it.double_check_enabled && it.is_blind_hidden ? `<div class="tiny" style="color:var(--warn-fg); margin-top:2px;">Druhý tester již test dokončil — jeho výsledek i poznámka jsou skryté, dokud nepotvrdíte vlastní test.</div>` : ""}
                    </div>
                    <button class="btn btn-ghost btn-sm" data-toggle-steps="${it.id}">${showSteps ? "Skrýt zadání" : "Zobrazit kroky"}</button>
                  </div>

                  ${
                    showSteps
                      ? `<div class="steps-box">
                           ${it.scenario_description ? `<div class="small muted">${esc(it.scenario_description)}</div>` : ""}
                           <div><div class="tiny" style="font-weight:700; text-transform:uppercase; color:var(--text-muted);">Kroky</div><div class="steps-pre">${esc(it.scenario_steps || "Neuvedeno.")}</div></div>
                           <div><div class="tiny" style="font-weight:700; text-transform:uppercase; color:var(--text-muted);">Očekávaný výsledek</div><div class="steps-pre">${esc(it.scenario_expected_result || "Neuvedeno.")}</div></div>
                         </div>`
                      : ""
                  }

                  <div class="field">
                    <input class="input" id="note-${it.id}" placeholder="Volitelná poznámka k testu (bez údajů skutečných pacientů)…" />
                  </div>

                  <div class="paste-zone" data-paste-zone="${it.id}" tabindex="0">
                    <span>Snímky obrazovky: klikněte pro výběr souboru, přetáhněte sem, nebo stiskněte <strong>Ctrl+V</strong></span>
                    <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple data-file-inp="${it.id}" hidden />
                  </div>
                  <div class="thumb-row" id="staged-thumbs-${it.id}"></div>

                  <div class="exec-bar">
                    <span class="tiny muted">Potvrzením se automaticky zapíše vaše jméno (${esc(ctx.user.full_name)}) a aktuální čas.</span>
                    <div class="exec-actions">
                      <button class="btn btn-ok btn-sm" data-quick-exec="${it.id}:passed">✓ Úspěšný</button>
                      <button class="btn btn-danger-outline btn-sm" data-toggle-fail="${it.id}">✕ Neúspěšný</button>
                      <button class="btn btn-sm" data-quick-exec="${it.id}:not_testable">⊘ Nelze otestovat</button>
                    </div>
                  </div>

                  <div class="fail-panel" id="fail-panel-${it.id}" style="display:${showFail ? "flex" : "none"};">
                    <div class="field">
                      <label for="hd-${it.id}">Odkaz na požadavek v helpdesku (HD) *</label>
                      <input class="input" id="hd-${it.id}" placeholder="https://hd.nemocnice.cz/ticket/1234 nebo HD-1234" />
                    </div>
                    <label class="checkbox-row">
                      <input type="checkbox" id="blk-${it.id}" />
                      <strong>Blokr</strong> — tato chyba blokuje nasazení verze
                    </label>
                    <div style="display:flex; gap:8px; justify-content:flex-end;">
                      <button class="btn btn-sm" data-cancel-fail="${it.id}">Zrušit</button>
                      <button class="btn btn-danger btn-sm" data-submit-fail="${it.id}">Potvrdit neúspěšný test</button>
                    </div>
                  </div>
                </article>
              `;
            })
            .join("")}
        </div>
      `
      )
      .join("");
  };

  const renderConflictsTab = () => {
    if (pending_conflicts.length === 0) {
      return `
        <div class="card empty-state">
          <h3>Žádné rozpory k rozhodnutí</h3>
          <p class="small">Aktuálně nemáte přiřazen žádný otevřený rozpor dvojí slepé kontroly.</p>
        </div>
      `;
    }
    return pending_conflicts
      .map(
        (it) => `
        <article class="queue-card is-conflict">
          <div class="queue-card-head">
            <div>
              <div class="queue-badges">
                ${versionKindBadge(it.version_kind, it.version_number)}
                <span class="badge badge-conflict">Rozpor dvojí kontroly</span>
                <span class="badge badge-dc">Rozhoduje: ${esc(it.conflict_decider_label || "—")}</span>
              </div>
              <div class="queue-card-title">${esc(it.group_name)} — ${esc(it.scenario_title)}</div>
            </div>
            <button class="btn btn-ghost btn-sm" data-open-detail="${it.id}">Detail scénáře</button>
          </div>

          <div class="compare-grid">
            ${it.executions
              .map(
                (ex) => `
                <div class="compare-card">
                  <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
                    <strong>Slot ${ex.slot}: ${esc(ex.executed_by ? ex.executed_by.full_name : "—")}</strong>
                    ${statusBadge(ex.result, ex.result_label, ex.is_blocker)}
                  </div>
                  <div class="tiny muted num">${esc(ex.executed_role_label)} · ${esc(ex.executed_at_cz)}</div>
                  ${ex.hd_link ? `<div class="small">HD: ${renderHdLink(ex.hd_link)}</div>` : ""}
                  <div class="small" style="white-space:pre-wrap; color:var(--text-secondary);">${esc(ex.note || "Bez poznámky.")}</div>
                  ${
                    ex.attachments && ex.attachments.length
                      ? `<div class="thumb-row">${ex.attachments
                          .map((a) => `<div class="thumb-item"><img src="${esc(a.url)}" alt="${esc(a.original_filename)}" data-lightbox="${esc(a.url)}" /></div>`)
                          .join("")}</div>`
                      : ""
                  }
                </div>
              `
              )
              .join("")}
          </div>

          <div style="border-top:1px solid var(--err-bd); padding-top:12px; display:flex; flex-direction:column; gap:10px;">
            <h3>Vaše konečné rozhodnutí</h3>
            <div class="form-grid">
              <div class="field">
                <label for="conf-res-${it.id}">Finální výsledek</label>
                <select class="select" id="conf-res-${it.id}" data-conf-sel="${it.id}">
                  <option value="passed">Úspěšný</option>
                  <option value="failed">Neúspěšný</option>
                  <option value="not_testable">Nelze otestovat</option>
                </select>
              </div>
              <div class="field" id="conf-hd-wrap-${it.id}" style="display:none;">
                <label for="conf-hd-${it.id}">Odkaz na HD *</label>
                <input class="input" id="conf-hd-${it.id}" placeholder="https://hd.nemocnice.cz/ticket/..." />
              </div>
            </div>
            <label class="checkbox-row" id="conf-blk-wrap-${it.id}" style="display:none;">
              <input type="checkbox" id="conf-blk-${it.id}" />
              <strong>Blokr</strong> — chyba blokuje nasazení
            </label>
            <div class="field">
              <label for="conf-note-${it.id}">Zdůvodnění rozhodnutí (zapíše se do testování i PDF reportu)</label>
              <textarea class="textarea" id="conf-note-${it.id}" placeholder="Proč byl zvolen tento výsledek…"></textarea>
            </div>
            <div style="display:flex; justify-content:flex-end;">
              <button class="btn btn-primary btn-sm" data-resolve-conflict="${it.id}">Uložit rozhodnutí rozporu</button>
            </div>
          </div>
        </article>
      `
      )
      .join("");
  };

  const renderCompletedTab = () => {
    if (completed_items.length === 0) {
      return `
        <div class="card empty-state">
          <h3>Zatím nemáte žádné dokončené testy v otevřených verzích</h3>
        </div>
      `;
    }
    return `
      <div class="card table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Verze</th>
              <th>Skupina / Scénář</th>
              <th>Váš / Celkový stav</th>
              <th>Provedeno</th>
              <th class="right"></th>
            </tr>
          </thead>
          <tbody>
            ${completed_items
              .map((it) => {
                const ownExec = it.executions.find((e) => e.executed_by && e.executed_by.id === ctx.user.id);
                const statusHtml = it.is_blind_hidden && ownExec
                  ? `${statusBadge(ownExec.result, ownExec.result_label, ownExec.is_blocker)} <span class="badge badge-blind_waiting">Čeká na 2. testera</span>`
                  : statusBadge(it.effective_status, it.effective_status_label, it.effective_is_blocker);
                const ts = ownExec ? ownExec.executed_at_cz : it.executions[0] ? it.executions[0].executed_at_cz : "—";
                return `
                  <tr class="row-clickable" data-open-detail="${it.id}">
                    <td>${versionKindBadge(it.version_kind, it.version_number)}</td>
                    <td>
                      <div style="font-weight:600; color:var(--navy);">${esc(it.scenario_title)}</div>
                      <div class="tiny muted">${esc(it.group_name)}</div>
                    </td>
                    <td>${statusHtml}</td>
                    <td class="tiny num">${esc(ts)}</td>
                    <td class="right"><span class="btn btn-ghost btn-xs">${it.viewer_can_edit_confirmed || (it.is_blind_hidden && ownExec && ctx.user.can_edit_confirmed_results) ? "Detail / Upravit →" : "Detail →"}</span></td>
                  </tr>
                `;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  };

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Moje fronta testů</h1>
        <p class="page-header-sub">Scénáře otevřených verzí přiřazené vašim skupinám. Potvrzení probíhá jedním kliknutím.</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-ghost" id="queue-refresh">Obnovit</button>
      </div>
    </div>

    <div class="tabs">
      <button class="tab-btn ${queueState.tab === "pending" ? "active" : ""}" data-tab="pending">
        Čekající testy <span class="badge badge-pending">${counts.pending}</span>
      </button>
      <button class="tab-btn ${queueState.tab === "conflicts" ? "active" : ""}" data-tab="conflicts">
        Rozpory k rozhodnutí <span class="badge ${counts.conflicts > 0 ? "badge-blocker" : "badge-not_testable"}">${counts.conflicts}</span>
      </button>
      <button class="tab-btn ${queueState.tab === "completed" ? "active" : ""}" data-tab="completed">
        Dokončené (otevřené verze) <span class="badge badge-not_testable">${counts.completed}</span>
      </button>
    </div>

    ${
      queueState.tab === "pending"
        ? renderPendingTab()
        : queueState.tab === "conflicts"
          ? renderConflictsTab()
          : renderCompletedTab()
    }
  `;

  container.querySelector("#queue-refresh").addEventListener("click", async () => {
    await ctx.refreshBadges();
    await renderQueue(container, ctx);
  });

  container.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      queueState.tab = btn.dataset.tab;
      renderQueue(container, ctx);
    });
  });

  container.querySelectorAll("[data-toggle-steps]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.toggleSteps);
      if (queueState.openSteps.has(id)) queueState.openSteps.delete(id);
      else queueState.openSteps.add(id);
      renderQueue(container, ctx);
    });
  });

  container.querySelectorAll("[data-toggle-fail]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.toggleFail);
      queueState.openFailPanels.add(id);
      container.querySelector(`#fail-panel-${id}`).style.display = "flex";
      container.querySelector(`#hd-${id}`).focus();
    });
  });

  container.querySelectorAll("[data-cancel-fail]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.cancelFail);
      queueState.openFailPanels.delete(id);
      container.querySelector(`#fail-panel-${id}`).style.display = "none";
    });
  });

  // File staging (click, drag & drop, Ctrl+V paste)
  const addFiles = (vsId, fileList) => {
    const arr = getStaged(vsId);
    for (const f of fileList) {
      if (f.type && f.type.startsWith("image/")) {
        arr.push(f);
      } else {
        toast("Povoleny jsou pouze obrázky (PNG, JPEG, WEBP, GIF).", "err");
      }
    }
    renderStagedThumbs(container, vsId);
  };

  container.querySelectorAll("[data-paste-zone]").forEach((zone) => {
    const vsId = Number(zone.dataset.pasteZone);
    const inp = zone.querySelector("input[type='file']");
    renderStagedThumbs(container, vsId);

    zone.addEventListener("click", () => inp.click());
    inp.addEventListener("change", () => addFiles(vsId, inp.files));
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("dragover");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("dragover");
      if (e.dataTransfer && e.dataTransfer.files) addFiles(vsId, e.dataTransfer.files);
    });
  });

  // Allow Ctrl+V image paste anywhere inside a queue card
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
        toast("Snímek ze schránky byl připraven k přiložení.", "ok");
      }
    });
  });

  // 1-Click execution (passed / not_testable)
  container.querySelectorAll("[data-quick-exec]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const [idStr, result] = btn.dataset.quickExec.split(":");
      const vsId = Number(idStr);
      const note = container.querySelector(`#note-${vsId}`).value;
      btn.disabled = true;
      try {
        const res = await api.post(`/api/version-scenarios/${vsId}/execute`, {
          result,
          note,
          hd_link: null,
          is_blocker: false,
        });
        const attFail = await uploadStagedForExecution(vsId, res.execution_id);
        toast(
          attFail > 0
            ? `Test uložen, ale ${attFail} přílohu se nepodařilo nahrát.`
            : result === "passed"
              ? "Test potvrzen jako Úspěšný."
              : "Test označen jako Nelze otestovat.",
          attFail > 0 ? "info" : "ok"
        );
        await ctx.refreshBadges();
        await renderQueue(container, ctx);
      } catch (err) {
        btn.disabled = false;
        toast(err.message, "err");
      }
    });
  });

  // Failed execution (with mandatory HD link + blocker flag)
  container.querySelectorAll("[data-submit-fail]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const vsId = Number(btn.dataset.submitFail);
      const note = container.querySelector(`#note-${vsId}`).value;
      const hdLink = container.querySelector(`#hd-${vsId}`).value.trim();
      const isBlocker = container.querySelector(`#blk-${vsId}`).checked;
      if (!hdLink) {
        toast("U neúspěšného testu je povinný odkaz na požadavek v HD.", "err");
        container.querySelector(`#hd-${vsId}`).focus();
        return;
      }
      btn.disabled = true;
      try {
        const res = await api.post(`/api/version-scenarios/${vsId}/execute`, {
          result: "failed",
          note,
          hd_link: hdLink,
          is_blocker: isBlocker,
        });
        await uploadStagedForExecution(vsId, res.execution_id);
        queueState.openFailPanels.delete(vsId);
        toast(isBlocker ? "Neúspěšný test uložen jako BLOKR." : "Neúspěšný test byl uložen.", "ok");
        await ctx.refreshBadges();
        await renderQueue(container, ctx);
      } catch (err) {
        btn.disabled = false;
        toast(err.message, "err");
      }
    });
  });

  // Conflict resolution UI
  container.querySelectorAll("[data-conf-sel]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const id = sel.dataset.confSel;
      const isFail = sel.value === "failed";
      container.querySelector(`#conf-hd-wrap-${id}`).style.display = isFail ? "flex" : "none";
      container.querySelector(`#conf-blk-wrap-${id}`).style.display = isFail ? "inline-flex" : "none";
    });
  });

  container.querySelectorAll("[data-resolve-conflict]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const vsId = Number(btn.dataset.resolveConflict);
      const result = container.querySelector(`#conf-res-${vsId}`).value;
      const hd = container.querySelector(`#conf-hd-${vsId}`).value.trim();
      const blk = container.querySelector(`#conf-blk-${vsId}`).checked;
      const note = container.querySelector(`#conf-note-${vsId}`).value;
      if (result === "failed" && !hd) {
        toast("Při výsledku Neúspěšný je nutné doplnit odkaz na HD.", "err");
        return;
      }
      btn.disabled = true;
      try {
        await api.post(`/api/version-scenarios/${vsId}/resolve-conflict`, {
          result,
          hd_link: hd || null,
          is_blocker: result === "failed" ? blk : false,
          note,
          reason: note,
        });
        toast("Rozpor dvojí kontroly byl vyřešen a zapsán do historie.", "ok");
        await ctx.refreshBadges();
        await renderQueue(container, ctx);
      } catch (err) {
        btn.disabled = false;
        toast(err.message, "err");
      }
    });
  });

  container.querySelectorAll("[data-lightbox]").forEach((img) => {
    img.addEventListener("click", () => openLightbox(img.dataset.lightbox, img.alt));
  });

  container.querySelectorAll("[data-open-detail]").forEach((el) => {
    el.addEventListener("click", async () => {
      await openScenarioDrawer(Number(el.dataset.openDetail), ctx, () => renderQueue(container, ctx));
    });
  });
}
