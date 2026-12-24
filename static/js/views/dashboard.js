import { api } from "../api.js";
import {
  changeTypeLabel,
  esc,
  facts,
  fieldError,
  formatBytes,
  instructions,
  keepFocus,
  notice,
  openDrawer,
  openLightbox,
  plural,
  pluralWord,
  renderHdLink,
  scenarioCellButton,
  statusCell,
  statusLabel,
  statusText,
  tag,
  toast,
  userOptionsHtml,
  versionName,
  versionStatusTag,
} from "../ui.js";

const dashState = {
  scopeFilter: "combined", // 'combined' nebo id verze
  statusFilter: "all",
  expandedGroups: new Set(),
  initializedGroups: false,
};

const names = (users) => users.map((u) => u.full_name).join(", ");

/* ── Boční panel s detailem testu ──────────────────────── */

function recordHtml(ex, item, ctx) {
  const who = ex.executed_by ? ex.executed_by.full_name : "Neznámý uživatel";
  const isOpen = item.version_status === "open";
  const canRemove = isOpen && (ctx.user.can_edit_confirmed_results || (ex.executed_by && ex.executed_by.id === ctx.user.id));
  const thumbs = (ex.attachments || [])
    .map(
      (a) => `
      <div class="thumb" title="${esc(a.original_filename)} (${formatBytes(a.size_bytes)})">
        <button type="button" class="thumb-open" data-lightbox="${esc(a.url)}" data-alt="${esc(a.original_filename)}"><img src="${esc(a.url)}" alt="Zvětšit snímek ${esc(a.original_filename)}" /></button>
        ${canRemove ? `<button type="button" class="thumb-remove" data-del-att="${a.id}" aria-label="Odebrat snímek ${esc(a.original_filename)}">×</button>` : ""}
      </div>`
    )
    .join("");

  return `
    <div class="record">
      <div class="row row-between">
        <div>
          <strong>${esc(who)}</strong>
          <div class="small soft">${item.double_check_enabled ? `${ex.slot}. kontrola, ` : ""}${esc(ex.executed_role_label.charAt(0).toLowerCase() + ex.executed_role_label.slice(1))}</div>
        </div>
        ${statusLabel(ex.result, ex.result_label, ex.is_blocker)}
      </div>
      <div class="small soft">Provedeno ${esc(ex.executed_at_cz)}${ex.updated_at !== ex.executed_at ? `, upraveno ${esc(ex.updated_at_cz)}` : ""}</div>
      ${ex.hd_link ? `<div>Požadavek v helpdesku: ${renderHdLink(ex.hd_link)}</div>` : ""}
      ${ex.note ? `<div class="pre">${esc(ex.note)}</div>` : ""}
      ${thumbs ? `<div class="thumbs">${thumbs}</div>` : ""}
      ${
        ex.viewer_can_edit
          ? `<div class="row">
               <button type="button" class="btn btn-s" data-toggle-edit="${ex.id}" aria-expanded="false">Změnit výsledek</button>
               <button type="button" class="btn btn-s" data-pick-att="${ex.id}">Přiložit snímek</button>
               <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" data-upload-att="${ex.id}" hidden />
             </div>
             <div class="record-edit" id="edit-form-wrap-${ex.id}" hidden>
               <div class="field">
                 <label for="edit-res-${ex.id}">Výsledek</label>
                 <select class="select" id="edit-res-${ex.id}">
                   <option value="passed" ${ex.result === "passed" ? "selected" : ""}>Úspěšný</option>
                   <option value="failed" ${ex.result === "failed" ? "selected" : ""}>Neúspěšný</option>
                   <option value="not_testable" ${ex.result === "not_testable" ? "selected" : ""}>Nelze otestovat</option>
                 </select>
               </div>
               <div class="stack-s" id="edit-fail-fields-${ex.id}" ${ex.result === "failed" ? "" : "hidden"}>
                 <div class="field">
                   <label for="edit-hd-${ex.id}">Požadavek v helpdesku</label>
                   <input class="input" id="edit-hd-${ex.id}" type="url" inputmode="url" placeholder="https://helpdesk…/pozadavek/1234" value="${esc(ex.hd_link || "")}" />
                 </div>
                 <label class="check"><input type="checkbox" id="edit-blk-${ex.id}" ${ex.is_blocker ? "checked" : ""} /> <span>Blokr: s touto chybou nejde verzi nasadit</span></label>
               </div>
               <div class="field">
                 <label for="edit-note-${ex.id}">Poznámka (nepovinná)</label>
                 <textarea class="textarea" id="edit-note-${ex.id}">${esc(ex.note || "")}</textarea>
               </div>
               <div class="field">
                 <label for="edit-reason-${ex.id}">Důvod změny (nepovinný)</label>
                 <input class="input" id="edit-reason-${ex.id}" />
                 <div class="field-hint">Zůstane v historii u tohoto testu.</div>
               </div>
               <div class="row">
                 <button type="button" class="btn btn-primary btn-s" data-save-edit="${ex.id}">Uložit změnu</button>
                 <button type="button" class="btn btn-s" data-cancel-edit="${ex.id}">Zrušit</button>
               </div>
             </div>`
          : ""
      }
    </div>
  `;
}

function conflictHtml(item) {
  if (!item.has_conflict) return "";
  if (item.conflict_resolved && item.resolution) {
    const r = item.resolution;
    return notice(
      "ok",
      `<div class="stack-s">
        <strong>Rozpor je rozhodnutý: ${esc(statusText(r.result, r.result_label, r.is_blocker))}</strong>
        <div>Rozhodnutí: ${esc(r.resolved_by ? r.resolved_by.full_name : "neznámý uživatel")}, ${esc(r.resolved_at_cz)}</div>
        ${r.hd_link ? `<div>Požadavek v helpdesku: ${renderHdLink(r.hd_link)}</div>` : ""}
        ${r.note ? `<div class="pre">${esc(r.note)}</div>` : ""}
      </div>`
    );
  }
  const deciders = names(item.conflict_deciders || []);
  return notice(
    "bad",
    `<div>
      <strong>Testeři se neshodli na výsledku.</strong>
      <div>Rozhodne ${esc((item.conflict_decider_label || "hlavní tester").toLowerCase())}${deciders ? ` (${esc(deciders)})` : ""}.</div>
    </div>
    ${item.viewer_can_resolve_conflict ? `<button type="button" class="btn" id="drawer-go-queue">Rozhodnout rozpor</button>` : ""}`
  );
}

function historyHtml(item) {
  if (!item.history || item.history.length === 0) return "";
  const severity = (isBlocker) => (isBlocker ? "blokr" : "neblokující chyba");
  return `
    <section class="dialog-section">
      <h3>Historie změn</h3>
      <ul class="history">
        ${item.history
          .map((h) => {
            const detail =
              h.change_type === "blocker_reclassify"
                ? `z „${severity(h.old_is_blocker)}“ na „${severity(h.new_is_blocker)}“`
                : h.old_result_label
                  ? `z „${esc(statusText(h.old_result, h.old_result_label, h.old_is_blocker))}“ na „${esc(statusText(h.new_result, h.new_result_label, h.new_is_blocker))}“`
                  : `„${esc(statusText(h.new_result, h.new_result_label, h.new_is_blocker))}“`;
            return `
              <li>
                <div><strong>${esc(changeTypeLabel(h.change_type))}</strong> ${detail}</div>
                <div class="small soft">${esc(h.changed_by ? h.changed_by.full_name : "Neznámý uživatel")}, ${esc(h.changed_at_cz)}</div>
                ${h.reason ? `<div>Důvod: ${esc(h.reason)}</div>` : ""}
              </li>
            `;
          })
          .join("")}
      </ul>
    </section>
  `;
}

export async function openScenarioDrawer(vsId, ctx, onUpdated = null) {
  const [{ item }, dirRes] = await Promise.all([
    api.get(`/api/version-scenarios/${vsId}`),
    api.get("/api/users/directory"),
  ]);
  const users = dirRes.users || [];
  const isOpen = item.version_status === "open";

  let recordsHtml = "";
  if (item.is_blind_hidden && item.executions.length === 0) {
    const waiting = names(item.waiting_for_users || []);
    recordsHtml = notice(
      "wait",
      `<div><strong>Hotová je jedna kontrola ze dvou.</strong> <div>Výsledek prvního testera se zobrazí, až test potvrdí i druhý.${waiting ? ` Čeká se na: ${esc(waiting)}.` : ""}</div></div>`
    );
  } else if (item.executions.length === 0) {
    recordsHtml = `<p class="soft">Tento scénář v této verzi zatím nikdo neotestoval.</p>`;
  } else {
    recordsHtml = item.executions.map((ex) => recordHtml(ex, item, ctx)).join("");
  }

  const severityHtml = item.viewer_can_reclassify_blocker
    ? `
      <section class="dialog-section">
        <h3>Závažnost chyby</h3>
        <p>${item.effective_is_blocker ? "Chyba je označená jako blokr, verzi s ní nejde nasadit." : "Chyba není blokr, nasazení nebrání."}</p>
        <div class="field">
          <label for="reclass-reason">Důvod změny (nepovinný)</label>
          <input class="input" id="reclass-reason" />
        </div>
        <div class="row">
          <button type="button" class="btn ${item.effective_is_blocker ? "" : "btn-bad-outline"}" id="btn-reclassify-blocker" data-target="${item.effective_is_blocker ? "0" : "1"}">
            ${item.effective_is_blocker ? "Zrušit označení blokr" : "Označit jako blokr"}
          </button>
        </div>
      </section>
    `
    : "";

  const assignmentHtml =
    ctx.user.is_admin && isOpen
      ? `
      <section class="dialog-section">
        <h3>Kdo scénář testuje</h3>
        <label class="check">
          <input type="checkbox" id="drawer-dc-toggle" ${item.double_check_enabled ? "checked" : ""} ${item.double_check_enabled && item.completed_slots > 0 ? "disabled" : ""} />
          <span>Dvojí slepá kontrola: scénář nezávisle otestuje hlavní tester i zástup${item.double_check_enabled && item.completed_slots > 0 ? ". Po zapsání výsledku už nejde vypnout." : ""}</span>
        </label>
        <div class="form-grid">
          <div class="field">
            <label for="drawer-s1-del">Místo hlavního testera</label>
            <select id="drawer-s1-del" class="select">${userOptionsHtml(users, item.slot1_delegate_own ? item.slot1_delegate_own.id : null, "Podle nastavení skupiny")}</select>
          </div>
          <div class="field">
            <label for="drawer-s2-del">Místo zástupu</label>
            <select id="drawer-s2-del" class="select">${userOptionsHtml(users, item.slot2_delegate_own ? item.slot2_delegate_own.id : null, "Podle nastavení skupiny")}</select>
          </div>
        </div>
        <div class="row">
          <button type="button" class="btn" id="btn-save-vs-settings">Uložit přiřazení</button>
        </div>
      </section>
    `
      : "";

  const bodyHtml = `
    <div class="row">
      ${statusLabel(item.effective_status, item.effective_status_label, item.effective_is_blocker)}
      ${item.is_overdue ? tag(`Po termínu o ${item.overdue_hours} h`, "wait") : ""}
      ${item.double_check_enabled ? tag(`Dvojí kontrola, hotovo ${item.completed_slots} ze 2`) : ""}
      ${item.scenario_is_archived ? tag("Archivovaný scénář") : ""}
    </div>
    ${conflictHtml(item)}
    ${facts([
      ["Hlavní tester", item.group_lead_tester ? item.group_lead_tester.full_name : "Není určen"],
      ["Zástup", names(item.group_deputies) || "Není určen"],
      ["Termín testování", item.version_due_at_cz],
    ])}
    ${instructions(item)}
    <section class="dialog-section">
      <h3>Provedené testy</h3>
      ${recordsHtml}
    </section>
    ${severityHtml}
    ${assignmentHtml}
    ${historyHtml(item)}
  `;

  openDrawer({
    title: item.scenario_title,
    subtitle: `${item.group_name}, ${versionName(item.version_kind, item.version_number).toLowerCase()}`,
    bodyHtml,
    onMount(root, close) {
      root.querySelectorAll("[data-lightbox]").forEach((b) => {
        b.addEventListener("click", () => openLightbox(b.dataset.lightbox, b.dataset.alt));
      });

      const goQueue = root.querySelector("#drawer-go-queue");
      if (goQueue) {
        goQueue.addEventListener("click", () => {
          close();
          ctx.navigate("queue");
        });
      }

      const reload = async () => {
        await ctx.refreshBadges();
        if (onUpdated) await onUpdated();
        await openScenarioDrawer(vsId, ctx, onUpdated);
      };

      // Edit confirmed result toggles
      const setEditOpen = (id, open) => {
        root.querySelector(`#edit-form-wrap-${id}`).hidden = !open;
        const toggle = root.querySelector(`[data-toggle-edit="${id}"]`);
        toggle.setAttribute("aria-expanded", String(open));
        (open ? root.querySelector(`#edit-res-${id}`) : toggle).focus();
      };
      root.querySelectorAll("[data-toggle-edit]").forEach((btn) => {
        btn.addEventListener("click", () => setEditOpen(btn.dataset.toggleEdit, btn.getAttribute("aria-expanded") !== "true"));
      });
      root.querySelectorAll("[data-cancel-edit]").forEach((btn) => {
        btn.addEventListener("click", () => setEditOpen(btn.dataset.cancelEdit, false));
      });
      root.querySelectorAll("select[id^='edit-res-']").forEach((sel) => {
        sel.addEventListener("change", () => {
          const id = sel.id.replace("edit-res-", "");
          root.querySelector(`#edit-fail-fields-${id}`).hidden = sel.value !== "failed";
        });
      });
      root.querySelectorAll("[data-save-edit]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.dataset.saveEdit;
          const result = root.querySelector(`#edit-res-${id}`).value;
          const hd = root.querySelector(`#edit-hd-${id}`).value.trim();
          const isBlocker = root.querySelector(`#edit-blk-${id}`).checked;
          const note = root.querySelector(`#edit-note-${id}`).value;
          const reason = root.querySelector(`#edit-reason-${id}`).value;
          if (result === "failed" && !hd) {
            fieldError(root.querySelector(`#edit-hd-${id}`), "Doplňte požadavek v helpdesku. Bez něj nejde neúspěšný test uložit.");
            return;
          }
          try {
            await api.patch(`/api/executions/${id}`, {
              result,
              hd_link: hd || null,
              is_blocker: result === "failed" ? isBlocker : false,
              note,
              reason,
            });
            toast("Výsledek je změněný.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });

      // Upload attachment
      root.querySelectorAll("[data-pick-att]").forEach((btn) => {
        btn.addEventListener("click", () => root.querySelector(`[data-upload-att="${btn.dataset.pickAtt}"]`).click());
      });
      root.querySelectorAll("[data-upload-att]").forEach((inp) => {
        inp.addEventListener("change", async () => {
          const file = inp.files[0];
          if (!file) return;
          try {
            await api.upload(`/api/executions/${inp.dataset.uploadAtt}/attachments`, file);
            toast("Snímek je přiložený.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });

      // Delete attachment
      root.querySelectorAll("[data-del-att]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api.del(`/api/attachments/${btn.dataset.delAtt}`);
            toast("Snímek je odebraný.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });

      // Reclassify blocker
      const reclassBtn = root.querySelector("#btn-reclassify-blocker");
      if (reclassBtn) {
        reclassBtn.addEventListener("click", async () => {
          const target = reclassBtn.dataset.target === "1";
          const reason = root.querySelector("#reclass-reason").value;
          try {
            await api.post(`/api/version-scenarios/${vsId}/reclassify-blocker`, {
              is_blocker: target,
              reason,
            });
            toast(target ? "Chyba je označená jako blokr." : "Chyba už není blokr.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      }

      // Admin scenario double-check & delegation settings
      const saveVsBtn = root.querySelector("#btn-save-vs-settings");
      if (saveVsBtn) {
        saveVsBtn.addEventListener("click", async () => {
          const dc = root.querySelector("#drawer-dc-toggle").checked;
          const s1 = root.querySelector("#drawer-s1-del").value;
          const s2 = root.querySelector("#drawer-s2-del").value;
          try {
            await api.put(`/api/version-scenarios/${vsId}/settings`, {
              double_check_enabled: dc,
              slot1_delegate_user_id: s1 ? Number(s1) : null,
              slot2_delegate_user_id: s2 ? Number(s2) : null,
            });
            toast("Přiřazení je uložené.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      }
    },
  });
}

/* ── Přehled verze ─────────────────────────────────────── */

const FILTERS = [
  ["passed", "Úspěšné", (i) => i.effective_status === "passed"],
  ["blockers", "Blokry", (i) => i.effective_status === "failed" && i.effective_is_blocker],
  ["failed", "Neúspěšné", (i) => i.effective_status === "failed" && !i.effective_is_blocker],
  ["conflicts", "Rozpory", (i) => i.effective_status === "conflict"],
  ["blind_waiting", "Čeká na 2. kontrolu", (i) => i.effective_status === "blind_waiting"],
  ["pending", "Neprovedené", (i) => i.effective_status === "pending"],
  ["not_testable", "Nelze otestovat", (i) => i.effective_status === "not_testable"],
  ["overdue", "Po termínu", (i) => i.is_overdue],
];
const FILTER_CELLS = {
  passed: statusCell("passed", { size: "s" }),
  blockers: statusCell("failed", { size: "s", isBlocker: true }),
  failed: statusCell("failed", { size: "s" }),
  conflicts: statusCell("conflict", { size: "s" }),
  blind_waiting: statusCell("blind_waiting", { size: "s" }),
  pending: statusCell("pending", { size: "s" }),
  not_testable: statusCell("not_testable", { size: "s" }),
  overdue: statusCell("pending", { size: "s", isOverdue: true }),
};

function matchesFilter(item, key) {
  const f = FILTERS.find(([k]) => k === key);
  return f ? f[2](item) : true;
}

/** Počty se berou ze stejných podmínek jako filtry, takže číslo u filtru vždy sedí s výpisem. */
function countItems(items) {
  const c = { total: items.length };
  for (const [key, , test] of FILTERS) c[key] = items.filter(test).length;
  c.done = c.passed + c.failed + c.blockers + c.not_testable;
  return c;
}

/** Jedna věta o tom, co brání nasazení, a k ní podrobnosti. O nasazení aplikace nerozhoduje. */
function verdict(version, c) {
  const unfinished = c.total - c.done;
  const leftOpen =
    c.blockers > 0 || unfinished > 0
      ? ` Při uzavření zůstalo: ${[c.blockers > 0 ? plural(c.blockers, "blokr", "blokry", "blokrů") : "", unfinished > 0 ? plural(unfinished, "nedokončený test", "nedokončené testy", "nedokončených testů") : ""].filter(Boolean).join(" a ")}.`
      : "";
  if (version.status === "deployed") {
    return {
      cell: statusCell("passed", { size: "l" }),
      title: "Verze je nasazená a uzamčená",
      detail: version.approved_by ? `Nasazení schválil(a) ${version.approved_by}, ${version.approved_at_cz || version.approved_at}.${leftOpen}` : leftOpen.trim(),
    };
  }
  if (version.status === "rejected") {
    return { cell: statusCell("failed", { size: "l" }), title: "Verze je zamítnutá", detail: `Výsledky testů už nejde měnit.${leftOpen}` };
  }
  if (version.status === "withdrawn") {
    return { cell: statusCell("not_testable", { size: "l" }), title: "Verze je stažená z testování", detail: `Výsledky testů už nejde měnit.${leftOpen}` };
  }
  if (c.total === 0) {
    return { cell: statusCell("pending", { size: "l" }), title: "Verze zatím neobsahuje žádné testy", detail: "Přidejte scénáře do některé ze skupin." };
  }

  const left = c.total - c.done;
  const details = [];
  let cell;
  let title;
  if (c.blockers > 0) {
    cell = statusCell("failed", { size: "l", isBlocker: true });
    title = `Nasazení brání ${plural(c.blockers, "blokr", "blokry", "blokrů")}`;
    if (left > 0) details.push(`Zbývá dokončit ${left} z ${plural(c.total, "testu", "testů", "testů")}.`);
  } else if (left > 0) {
    cell = statusCell("pending", { size: "l", isOverdue: c.overdue > 0 });
    title = `Zbývá dokončit ${left} z ${plural(c.total, "testu", "testů", "testů")}`;
  } else {
    cell = statusCell("passed", { size: "l" });
    title = "Všechny testy jsou dokončené";
    details.push(
      c.failed > 0
        ? `${plural(c.failed, "test skončil neúspěšně", "testy skončily neúspěšně", "testů skončilo neúspěšně")}, žádná chyba není blokr.`
        : "Žádný neskončil neúspěšně."
    );
    details.push("O nasazení rozhoduje náměstek pro IT.");
  }
  if (c.conflicts > 0) details.push(`${plural(c.conflicts, "rozpor čeká", "rozpory čekají", "rozporů čeká")} na rozhodnutí.`);
  if (c.overdue > 0) details.push(`${plural(c.overdue, "test je", "testy jsou", "testů je")} po termínu.`);
  return { cell, title, detail: details.join(" ") };
}

function groupsForScope(data, scope) {
  if (scope === "combined") {
    return data.groups.map((g) => ({
      ...g,
      rows: g.scenarios.map((s) => ({
        item: s.combined,
        others: [s.main_item, ...(s.incremental_items || [])].filter((o) => o && o.id !== s.combined.id),
      })),
    }));
  }
  const map = new Map();
  for (const it of data.version_items[scope] || []) {
    if (!map.has(it.group_id)) {
      map.set(it.group_id, {
        group_id: it.group_id,
        group_name: it.group_name,
        lead_tester: it.group_lead_tester,
        deputies: it.group_deputies,
        rows: [],
      });
    }
    map.get(it.group_id).rows.push({ item: it, others: [] });
  }
  return Array.from(map.values());
}

function scenarioRowHtml({ item, others }, showVersion) {
  const who = item.is_blind_hidden
    ? `<span class="soft">Hotová 1 kontrola ze 2</span>`
    : item.executions
        .map(
          (e) => `<div>${item.double_check_enabled ? `${e.slot}. ` : ""}${esc(e.executed_by ? e.executed_by.full_name : "Neznámý uživatel")}<div class="small soft">${esc(e.executed_at_cz)}</div></div>`
        )
        .join("");
  const note = item.is_blind_hidden
    ? `<span class="soft">Zobrazí se po 2. kontrole.</span>`
    : `${item.effective_hd_link ? `<div>${renderHdLink(item.effective_hd_link)}</div>` : ""}${item.effective_note ? `<div class="clip soft" title="${esc(item.effective_note)}">${esc(item.effective_note)}</div>` : ""}`;
  const tags = [
    showVersion && item.version_kind === "incremental" ? tag(`Přírůstková ${item.version_number}`) : "",
    item.double_check_enabled ? tag(`Dvojí kontrola, hotovo ${item.completed_slots} ze 2`) : "",
    item.is_overdue ? tag("Po termínu", "wait") : "",
    item.scenario_is_archived ? tag("Archivovaný") : "",
  ].join("");
  const elsewhere = others
    .map((o) => `<div class="small soft">Ve verzi ${esc(o.version_number)}: ${esc(statusText(o.effective_status, o.effective_status_label, o.effective_is_blocker).toLowerCase())}</div>`)
    .join("");

  return `
    <tr>
      <td>
        <button type="button" class="link-btn" data-open-vs="${item.id}">${esc(item.scenario_title)}</button>
        ${tags ? `<div class="row">${tags}</div>` : ""}
        ${elsewhere}
      </td>
      <td class="col-result">${statusLabel(item.effective_status, item.effective_status_label, item.effective_is_blocker)}</td>
      <td class="col-who" data-label="Testoval(a)">${who}</td>
      <td data-label="Helpdesk a poznámka">${note}</td>
    </tr>
  `;
}

function groupHtml(g, showVersion) {
  const filter = dashState.statusFilter;
  const rows = g.rows.filter((r) => matchesFilter(r.item, filter));
  if (rows.length === 0) return "";
  const expanded = filter !== "all" || dashState.expandedGroups.has(g.group_id);
  const c = countItems(g.rows.map((r) => r.item));
  const lead = g.lead_tester ? `Testuje ${g.lead_tester.full_name}` : "Hlavní tester není určen";
  const deputies = g.deputies.length ? `, zastupuje ${names(g.deputies)}` : "";

  return `
    <section class="group">
      <div class="group-row">
        <button type="button" class="group-toggle" data-toggle-group="${g.group_id}" aria-expanded="${expanded}" ${filter !== "all" ? "disabled" : ""}>
          <svg class="chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="M5.5 2.5L11 8l-5.5 5.5"/></svg>
          <span><strong>${esc(g.group_name)}</strong><span>${esc(lead + deputies)}</span></span>
        </button>
        <div class="cell-strip">${g.rows.map((r) => scenarioCellButton(r.item, { dimmed: !matchesFilter(r.item, filter) })).join("")}</div>
        <div class="group-done">Hotovo ${c.done} z ${c.total}</div>
      </div>
      ${
        expanded
          ? `<div class="group-body table-wrap">
               <table class="table">
                 <thead><tr><th>Scénář</th><th>Výsledek</th><th>Testoval(a)</th><th>Helpdesk a poznámka</th></tr></thead>
                 <tbody>${rows.map((r) => scenarioRowHtml(r, showVersion)).join("")}</tbody>
               </table>
             </div>`
          : ""
      }
    </section>
  `;
}

export async function renderDashboard(container, ctx) {
  const data = await api.get("/api/dashboard");

  if (!data.has_version) {
    container.innerHTML = `
      <div class="page-head"><h1>Přehled verze</h1></div>
      <div class="sheet empty">
        <h2>Žádná verze se zatím netestuje</h2>
        <p class="soft measure">${ctx.user.is_admin ? "Založte hlavní verzi NIS Chameleon. Zařadí se do ní všechny aktivní scénáře a tady uvidíte, jak testování postupuje." : "Jakmile administrátor založí hlavní verzi NIS Chameleon, uvidíte tady, jak testování postupuje."}</p>
        ${ctx.user.is_admin ? `<button type="button" class="btn btn-primary" id="btn-go-versions">Přejít do správy verzí</button>` : ""}
      </div>
    `;
    const btn = container.querySelector("#btn-go-versions");
    if (btn) btn.addEventListener("click", () => ctx.navigate("versions"));
    return;
  }

  const mainV = data.main_version;
  const incVs = data.incremental_versions || [];
  if (!["combined", String(mainV.id), ...incVs.map((v) => String(v.id))].includes(dashState.scopeFilter)) {
    dashState.scopeFilter = "combined";
  }
  const isCombined = dashState.scopeFilter === "combined";
  const scopeVersion = isCombined ? mainV : [mainV, ...incVs].find((v) => String(v.id) === dashState.scopeFilter);

  const groups = groupsForScope(data, dashState.scopeFilter);
  const counts = countItems(groups.flatMap((g) => g.rows.map((r) => r.item)));

  // Při první návštěvě se rozbalí jen skupiny, kde něco brání nasazení. Zbytek je čitelný z políček.
  if (!dashState.initializedGroups) {
    dashState.initializedGroups = true;
    for (const g of groups) {
      const c = countItems(g.rows.map((r) => r.item));
      if (c.blockers > 0 || c.conflicts > 0) dashState.expandedGroups.add(g.group_id);
    }
  }

  const canExportPdf = ctx.user.is_admin || ctx.user.is_supervisor;
  const v = verdict(scopeVersion, counts);

  const scopeOptions = [
    ["combined", "Celkový stav"],
    [String(mainV.id), `Jen hlavní ${mainV.version_number}`],
    ...incVs.map((iv) => [String(iv.id), `Jen přírůstková ${iv.version_number}`]),
  ];
  const filterButton = (key, label, count, cell = "") =>
    `<button type="button" class="filter ${cell ? "" : "filter-plain"}" data-sfilter="${key}" aria-pressed="${dashState.statusFilter === key}">${cell}<span>${esc(label)}</span><b>${count}</b></button>`;

  const groupsHtml = groups.map((g) => groupHtml(g, incVs.length > 0 && isCombined)).join("");

  container.innerHTML = `
    <div class="page-head">
      <div>
        <div class="row">
          <h1>${esc(versionName(scopeVersion.kind, scopeVersion.version_number))}</h1>
          ${versionStatusTag(scopeVersion.status, scopeVersion.status_label)}
        </div>
        ${scopeVersion.note ? `<p class="measure">${esc(scopeVersion.note)}</p>` : ""}
      </div>
      <div class="row">
        <button type="button" class="btn btn-quiet" id="dash-refresh">Obnovit</button>
        ${ctx.user.is_admin ? `<button type="button" class="btn" id="dash-go-versions">Spravovat verze</button>` : ""}
        ${canExportPdf ? `<a class="btn" href="/api/versions/${mainV.id}/report.pdf">Stáhnout PDF report</a>` : ""}
      </div>
    </div>

    <div class="verdict">
      ${v.cell}
      <div class="verdict-title">${esc(v.title)}</div>
      ${v.detail ? `<div class="verdict-detail">${esc(v.detail)}</div>` : ""}
    </div>

    ${facts([
      ["Založeno", scopeVersion.created_at_cz],
      ["Termín testování", scopeVersion.due_at_cz],
      [pluralWord(incVs.length, "Přírůstková verze", "Přírůstkové verze", "Přírůstkové verze"), isCombined ? incVs.map((iv) => iv.version_number).join(", ") : ""],
    ])}

    <div class="sheet">
      <div class="toolbar">
        ${
          incVs.length
            ? `<div class="filters" role="group" aria-label="Verze">
                 ${scopeOptions.map(([id, label]) => `<button type="button" class="filter filter-plain" data-scope="${id}" aria-pressed="${dashState.scopeFilter === id}">${esc(label)}</button>`).join("")}
               </div>`
            : ""
        }
        <div class="filters" role="group" aria-label="Výsledky testů">
          ${filterButton("all", "Všechny testy", counts.total)}
          ${FILTERS.filter(([key]) => counts[key] > 0 || dashState.statusFilter === key)
            .map(([key, label]) => filterButton(key, key === "failed" && counts.blockers > 0 ? "Ostatní neúspěšné" : label, counts[key], FILTER_CELLS[key]))
            .join("")}
        </div>
      </div>
      ${
        groupsHtml ||
        `<div class="empty"><h2>Žádný test neodpovídá filtru</h2><button type="button" class="btn" id="btn-reset-filter">Zobrazit všechny testy</button></div>`
      }
    </div>
  `;

  const rerender = () => keepFocus(container, () => renderDashboard(container, ctx));

  container.querySelector("#dash-refresh").addEventListener("click", rerender);
  const goV = container.querySelector("#dash-go-versions");
  if (goV) goV.addEventListener("click", () => ctx.navigate("versions"));
  const btnRs = container.querySelector("#btn-reset-filter");
  if (btnRs) {
    btnRs.addEventListener("click", () => {
      dashState.statusFilter = "all";
      rerender();
    });
  }

  container.querySelectorAll("[data-scope]").forEach((btn) => {
    btn.addEventListener("click", () => {
      dashState.scopeFilter = btn.dataset.scope;
      rerender();
    });
  });

  container.querySelectorAll("[data-sfilter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      dashState.statusFilter = btn.dataset.sfilter;
      rerender();
    });
  });

  container.querySelectorAll("[data-toggle-group]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const gid = Number(btn.dataset.toggleGroup);
      if (dashState.expandedGroups.has(gid)) dashState.expandedGroups.delete(gid);
      else dashState.expandedGroups.add(gid);
      rerender();
    });
  });

  container.querySelectorAll("[data-open-vs], [data-cell-vs]").forEach((el) => {
    el.addEventListener("click", async () => {
      try {
        await openScenarioDrawer(Number(el.dataset.openVs || el.dataset.cellVs), ctx, rerender);
      } catch (err) {
        toast(err.message, "err");
      }
    });
  });
}
