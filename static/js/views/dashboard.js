import { api } from "../api.js";
import {
  changeTypeLabel,
  esc,
  formatBytes,
  openDrawer,
  openLightbox,
  renderHdLink,
  renderProgressBar,
  statusBadge,
  toast,
  userOptionsHtml,
  versionKindBadge,
  versionStatusBadge,
} from "../ui.js";

const dashState = {
  scopeFilter: "combined", // 'combined' or version id string
  statusFilter: "all",     // 'all' | 'overdue' | 'blockers' | 'conflicts' | 'pending' | 'failed' | 'not_testable' | 'passed'
  expandedGroups: new Set(),
  initializedGroups: false,
};

export async function openScenarioDrawer(vsId, ctx, onUpdated = null) {
  const [{ item }, dirRes] = await Promise.all([
    api.get(`/api/version-scenarios/${vsId}`),
    api.get("/api/users/directory"),
  ]);
  const users = dirRes.users || [];
  const isAdmin = ctx.user.is_admin;
  const isOpen = item.version_status === "open";

  const renderExecHtml = (ex) => {
    const who = ex.executed_by ? ex.executed_by.full_name : "—";
    const thumbs = (ex.attachments || [])
      .map(
        (a) => `
        <div class="thumb-item" title="${esc(a.original_filename)} (${formatBytes(a.size_bytes)})">
          <img src="${esc(a.url)}" alt="${esc(a.original_filename)}" data-lightbox="${esc(a.url)}" />
          ${isOpen && (ctx.user.can_edit_confirmed_results || (ex.executed_by && ex.executed_by.id === ctx.user.id)) ? `<button class="thumb-remove" data-del-att="${a.id}" title="Odebrat přílohu">×</button>` : ""}
        </div>`
      )
      .join("");

    return `
      <div class="compare-card" style="background:var(--surface);">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
          <div>
            <strong>${item.double_check_enabled ? `Slot ${ex.slot} · ` : ""}${esc(who)}</strong>
            <span class="tiny muted" style="margin-left:6px;">${esc(ex.executed_role_label)}</span>
          </div>
          ${statusBadge(ex.result, ex.result_label, ex.is_blocker)}
        </div>
        <div class="tiny muted num">Potvrzeno: ${esc(ex.executed_at_cz)}${ex.updated_at !== ex.executed_at ? ` · Upraveno: ${esc(ex.updated_at_cz)}` : ""}</div>
        ${ex.hd_link ? `<div class="small"><strong>HD odkaz:</strong> ${renderHdLink(ex.hd_link)}</div>` : ""}
        ${ex.note ? `<div class="small" style="white-space:pre-wrap; color:var(--text-secondary);">${esc(ex.note)}</div>` : `<div class="tiny muted">Bez poznámky.</div>`}
        ${thumbs ? `<div class="thumb-row" style="margin-top:4px;">${thumbs}</div>` : ""}
        ${
          ex.viewer_can_edit
            ? `<div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:4px;">
                 <button class="btn btn-xs" data-toggle-edit="${ex.id}">Upravit potvrzený výsledek</button>
                 <label class="btn btn-xs" style="cursor:pointer;">
                   + Přiložit snímek
                   <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" data-upload-att="${ex.id}" hidden />
                 </label>
               </div>
               <div id="edit-form-wrap-${ex.id}" style="display:none; margin-top:8px; padding-top:8px; border-top:1px solid var(--border);">
                 <div style="display:flex; flex-direction:column; gap:8px;">
                   <select class="select" id="edit-res-${ex.id}">
                     <option value="passed" ${ex.result === "passed" ? "selected" : ""}>Úspěšný</option>
                     <option value="failed" ${ex.result === "failed" ? "selected" : ""}>Neúspěšný</option>
                     <option value="not_testable" ${ex.result === "not_testable" ? "selected" : ""}>Nelze otestovat</option>
                   </select>
                   <div id="edit-fail-fields-${ex.id}" style="display:${ex.result === "failed" ? "flex" : "none"}; flex-direction:column; gap:8px;">
                     <input class="input" id="edit-hd-${ex.id}" placeholder="Povinný odkaz na požadavek v HD" value="${esc(ex.hd_link || "")}" />
                     <label class="checkbox-row"><input type="checkbox" id="edit-blk-${ex.id}" ${ex.is_blocker ? "checked" : ""} /> Blokr nasazení</label>
                   </div>
                   <textarea class="textarea" id="edit-note-${ex.id}" placeholder="Poznámka">${esc(ex.note || "")}</textarea>
                   <input class="input" id="edit-reason-${ex.id}" placeholder="Důvod změny (uloží se do historie)" />
                   <div style="display:flex; gap:6px;">
                     <button class="btn btn-primary btn-xs" data-save-edit="${ex.id}">Uložit změnu</button>
                     <button class="btn btn-xs" data-cancel-edit="${ex.id}">Zrušit</button>
                   </div>
                 </div>
               </div>`
            : ""
        }
      </div>
    `;
  };

  let execSectionHtml = "";
  if (item.is_blind_hidden && item.executions.length === 0) {
    const waitingNames = (item.waiting_for_users || []).map((u) => u.full_name).join(", ");
    execSectionHtml = `
      <div class="banner banner-warn">
        <div>
          <strong>Dvojí slepá kontrola (1/2 dokončeno)</strong><br/>
          <span class="small">Výsledek i poznámka prvního testera zůstávají skryté, dokud test nepotvrdí oba testeři.${waitingNames ? ` Čeká se na: ${esc(waitingNames)}.` : ""}</span>
        </div>
      </div>
    `;
  } else if (item.executions.length === 0) {
    execSectionHtml = `<div class="small muted">Tento scénář ještě nebyl v této verzi otestován.</div>`;
  } else {
    execSectionHtml = item.executions.map(renderExecHtml).join("");
  }

  let conflictHtml = "";
  if (item.has_conflict) {
    if (item.conflict_resolved && item.resolution) {
      const r = item.resolution;
      conflictHtml = `
        <div class="banner banner-ok">
          <div>
            <strong>Rozpor dvojí kontroly vyřešen (${esc(item.conflict_decider_label || "")})</strong><br/>
            <span class="small">Rozhodl(a): <strong>${esc(r.resolved_by ? r.resolved_by.full_name : "—")}</strong> (${esc(r.resolved_at_cz)}) → ${esc(r.result_label)}${r.result === "failed" && r.is_blocker ? " [BLOKR]" : ""}</span>
            ${r.hd_link ? `<div class="small">HD: ${renderHdLink(r.hd_link)}</div>` : ""}
            ${r.note ? `<div class="small" style="margin-top:3px;">${esc(r.note)}</div>` : ""}
          </div>
        </div>
      `;
    } else {
      const decNames = (item.conflict_deciders || []).map((u) => u.full_name).join(", ");
      conflictHtml = `
        <div class="banner banner-err">
          <div>
            <strong>Rozpor dvojí kontroly — čeká na rozhodnutí</strong><br/>
            <span class="small">Rozhoduje: ${esc(item.conflict_decider_label || "—")}${decNames ? ` (${esc(decNames)})` : ""}</span>
          </div>
          ${item.viewer_can_resolve_conflict ? `<button class="btn btn-danger btn-xs" id="drawer-go-queue">Rozhodnout ve frontě</button>` : ""}
        </div>
      `;
    }
  }

  const reclassifyHtml = item.viewer_can_reclassify_blocker
    ? `
      <div class="drawer-section">
        <h3>Překvalifikace blokru (Administrátor)</h3>
        <div class="small muted">Aktuálně: <strong>${item.effective_is_blocker ? "Blokr nasazení" : "Neblokující chyba"}</strong></div>
        <input class="input" id="reclass-reason" placeholder="Volitelné zdůvodnění překvalifikace" />
        <div>
          <button class="btn ${item.effective_is_blocker ? "" : "btn-danger-outline"} btn-sm" id="btn-reclassify-blocker" data-target="${item.effective_is_blocker ? "0" : "1"}">
            ${item.effective_is_blocker ? "Překvalifikovat na neblokující chybu" : "Označit jako BLOKR nasazení"}
          </button>
        </div>
      </div>
    `
    : "";

  const adminDcHtml =
    isAdmin && isOpen
      ? `
      <div class="drawer-section">
        <h3>Dvojí slepá kontrola a ad hoc delegace (Administrátor)</h3>
        <label class="checkbox-row">
          <input type="checkbox" id="drawer-dc-toggle" ${item.double_check_enabled ? "checked" : ""} />
          Aktivní režim dvojí slepé kontroly pro tento scénář
        </label>
        <div class="form-grid">
          <div class="field">
            <label for="drawer-s1-del">Ad hoc delegát (slot 1 — hlavní)</label>
            <select id="drawer-s1-del" class="select">${userOptionsHtml(users, item.slot1_delegate_own ? item.slot1_delegate_own.id : null, "— Výchozí (hlavní tester) —")}</select>
          </div>
          <div class="field">
            <label for="drawer-s2-del">Ad hoc delegát (slot 2 — zástup)</label>
            <select id="drawer-s2-del" class="select">${userOptionsHtml(users, item.slot2_delegate_own ? item.slot2_delegate_own.id : null, "— Výchozí (zástupové) —")}</select>
          </div>
        </div>
        <div>
          <button class="btn btn-navy btn-sm" id="btn-save-vs-settings">Uložit nastavení scénáře</button>
        </div>
      </div>
    `
      : "";

  const historyHtml =
    item.history && item.history.length > 0
      ? `
      <div class="drawer-section">
        <h3>Historie změn a rozhodnutí</h3>
        ${item.history
          .map((h) => {
            const who = h.changed_by ? h.changed_by.full_name : "—";
            let detail = "";
            if (h.change_type === "blocker_reclassify") {
              detail = `${h.old_is_blocker ? "Blokr" : "Neblokující"} → <strong>${h.new_is_blocker ? "Blokr" : "Neblokující"}</strong>`;
            } else {
              const oldLbl = h.old_result_label || "—";
              const newLbl = h.new_result_label || "—";
              detail = `${esc(oldLbl)}${h.old_is_blocker ? " [BLOKR]" : ""} → <strong>${esc(newLbl)}${h.new_is_blocker ? " [BLOKR]" : ""}</strong>`;
            }
            return `
              <div class="history-item">
                <div><strong>${esc(changeTypeLabel(h.change_type))}</strong> · ${detail}</div>
                <div class="tiny muted">${esc(who)} · ${esc(h.changed_at_cz)}</div>
                ${h.reason ? `<div class="tiny" style="margin-top:2px;">Důvod: ${esc(h.reason)}</div>` : ""}
              </div>
            `;
          })
          .join("")}
      </div>
    `
      : "";

  const bodyHtml = `
    <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
      ${versionKindBadge(item.version_kind, item.version_number)}
      ${statusBadge(item.effective_status, item.effective_status_label, item.effective_is_blocker)}
      ${item.is_overdue ? `<span class="badge badge-overdue">Po termínu (+${item.overdue_hours} h)</span>` : ""}
      ${item.double_check_enabled ? `<span class="badge badge-dc">Dvojí kontrola (${item.completed_slots}/2)</span>` : ""}
      ${item.scenario_is_archived ? `<span class="badge badge-not_testable">Archivovaný scénář</span>` : ""}
    </div>

    ${item.scenario_description ? `<div class="small" style="color:var(--text-secondary);">${esc(item.scenario_description)}</div>` : ""}

    <div class="steps-box">
      <div>
        <div class="tiny" style="font-weight:700; text-transform:uppercase; color:var(--text-muted); margin-bottom:3px;">Kroky testu</div>
        <div class="steps-pre">${esc(item.scenario_steps || "Neuvedeno.")}</div>
      </div>
      <div>
        <div class="tiny" style="font-weight:700; text-transform:uppercase; color:var(--text-muted); margin-bottom:3px;">Očekávaný výsledek</div>
        <div class="steps-pre">${esc(item.scenario_expected_result || "Neuvedeno.")}</div>
      </div>
    </div>

    <div class="small muted">
      Hlavní tester: <strong>${esc(item.group_lead_tester ? item.group_lead_tester.full_name : "—")}</strong>
      · Zástupové: ${item.group_deputies.length ? esc(item.group_deputies.map((u) => u.full_name).join(", ")) : "—"}
      · Termín: <strong class="num">${esc(item.version_due_at_cz)}</strong>
    </div>

    ${conflictHtml}

    <div class="drawer-section">
      <h3>Záznamy provedených testů</h3>
      ${execSectionHtml}
    </div>

    ${reclassifyHtml}
    ${adminDcHtml}
    ${historyHtml}
  `;

  openDrawer({
    title: item.scenario_title,
    subtitle: `${item.group_name} · Verze ${item.version_number}`,
    bodyHtml,
    onMount(root, close) {
      root.querySelectorAll("[data-lightbox]").forEach((img) => {
        img.addEventListener("click", () => openLightbox(img.dataset.lightbox, img.alt));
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
      root.querySelectorAll("[data-toggle-edit]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const id = btn.dataset.toggleEdit;
          const wrap = root.querySelector(`#edit-form-wrap-${id}`);
          wrap.style.display = wrap.style.display === "none" ? "block" : "none";
        });
      });
      root.querySelectorAll("[data-cancel-edit]").forEach((btn) => {
        btn.addEventListener("click", () => {
          root.querySelector(`#edit-form-wrap-${btn.dataset.cancelEdit}`).style.display = "none";
        });
      });
      root.querySelectorAll("select[id^='edit-res-']").forEach((sel) => {
        sel.addEventListener("change", () => {
          const id = sel.id.replace("edit-res-", "");
          root.querySelector(`#edit-fail-fields-${id}`).style.display = sel.value === "failed" ? "flex" : "none";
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
          try {
            await api.patch(`/api/executions/${id}`, {
              result,
              hd_link: hd || null,
              is_blocker: result === "failed" ? isBlocker : false,
              note,
              reason,
            });
            toast("Výsledek testu byl upraven a zapsán do historie.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });

      // Upload attachment
      root.querySelectorAll("[data-upload-att]").forEach((inp) => {
        inp.addEventListener("change", async () => {
          const file = inp.files[0];
          if (!file) return;
          try {
            await api.upload(`/api/executions/${inp.dataset.uploadAtt}/attachments`, file);
            toast("Snímek obrazovky byl přiložen.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });

      // Delete attachment
      root.querySelectorAll("[data-del-att]").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          e.stopPropagation();
          try {
            await api.del(`/api/attachments/${btn.dataset.delAtt}`);
            toast("Příloha byla odebrána.", "ok");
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
            toast(target ? "Chyba byla označena jako blokr." : "Chyba byla překvalifikována na neblokující.", "ok");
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
            toast("Nastavení dvojí kontroly a delegace bylo uloženo.", "ok");
            await reload();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      }
    },
  });
}

function matchesStatusFilter(item, filter) {
  if (filter === "all") return true;
  if (filter === "overdue") return item.is_overdue;
  if (filter === "blockers") return item.effective_status === "failed" && item.effective_is_blocker;
  if (filter === "conflicts") return item.effective_status === "conflict";
  if (filter === "pending") return item.effective_status === "pending" || item.effective_status === "blind_waiting";
  if (filter === "failed") return item.effective_status === "failed";
  if (filter === "not_testable") return item.effective_status === "not_testable";
  if (filter === "passed") return item.effective_status === "passed";
  return true;
}

export async function renderDashboard(container, ctx) {
  const data = await api.get("/api/dashboard");

  if (!data.has_version) {
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1>Dashboard testování</h1>
          <p class="page-header-sub">Přehled aktuální hlavní verze NIS Chameleon a jejích přírůstkových verzí.</p>
        </div>
      </div>
      <div class="card empty-state">
        <h3>Zatím není založena žádná hlavní verze</h3>
        <p class="small">Jakmile administrátor založí novou hlavní verzi NIS Chameleon, zobrazí se zde průběžný stav testování po skupinách.</p>
        ${ctx.user.is_admin ? `<button class="btn btn-primary" id="btn-go-versions">Přejít do správy verzí</button>` : ""}
      </div>
    `;
    const btn = container.querySelector("#btn-go-versions");
    if (btn) btn.addEventListener("click", () => ctx.navigate("versions"));
    return;
  }

  const mainV = data.main_version;
  const incVs = data.incremental_versions || [];
  const validScopes = ["combined", String(mainV.id), ...incVs.map((v) => String(v.id))];
  if (!validScopes.includes(dashState.scopeFilter)) {
    dashState.scopeFilter = "combined";
  }

  const activeScopeVersion =
    dashState.scopeFilter === "combined"
      ? mainV
      : [mainV, ...incVs].find((v) => String(v.id) === dashState.scopeFilter) || mainV;

  const counts =
    dashState.scopeFilter === "combined" ? data.combined_counts : activeScopeVersion.counts;

  // Build group rows for selected scope
  let groupsForScope = [];
  if (dashState.scopeFilter === "combined") {
    groupsForScope = data.groups.map((g) => ({
      group_id: g.group_id,
      group_name: g.group_name,
      lead_tester: g.lead_tester,
      deputies: g.deputies,
      counts: g.counts,
      rows: g.scenarios.map((s) => ({
        item: s.combined,
        source_label:
          s.combined_source === "incremental"
            ? `v${s.combined_version_number} (přír.)`
            : `v${mainV.version_number}`,
        main_item: s.main_item,
        inc_items: s.incremental_items,
      })),
    }));
  } else {
    const vItems = data.version_items[dashState.scopeFilter] || [];
    const gMap = new Map();
    for (const it of vItems) {
      if (!gMap.has(it.group_id)) {
        gMap.set(it.group_id, {
          group_id: it.group_id,
          group_name: it.group_name,
          lead_tester: it.group_lead_tester,
          deputies: it.group_deputies,
          counts: { total: 0, passed: 0, failed: 0, blockers: 0, not_testable: 0, pending: 0, blind_waiting: 0, conflicts: 0, overdue: 0 },
          rows: [],
        });
      }
      const g = gMap.get(it.group_id);
      g.counts.total++;
      if (it.effective_status === "passed") g.counts.passed++;
      else if (it.effective_status === "failed") {
        g.counts.failed++;
        if (it.effective_is_blocker) g.counts.blockers++;
      } else if (it.effective_status === "not_testable") g.counts.not_testable++;
      else if (it.effective_status === "conflict") {
        g.counts.pending++;
        g.counts.conflicts++;
      } else if (it.effective_status === "blind_waiting") {
        g.counts.pending++;
        g.counts.blind_waiting++;
      } else g.counts.pending++;
      if (it.is_overdue) g.counts.overdue++;

      g.rows.push({
        item: it,
        source_label: `v${it.version_number}`,
        main_item: null,
        inc_items: [],
      });
    }
    groupsForScope = Array.from(gMap.values());
  }

  // Auto-expand groups with overdue/blockers/conflicts on first visit
  if (!dashState.initializedGroups) {
    dashState.initializedGroups = true;
    for (const g of groupsForScope) {
      if (g.counts.overdue > 0 || g.counts.blockers > 0 || g.counts.conflicts > 0) {
        dashState.expandedGroups.add(g.group_id);
      }
    }
    if (dashState.expandedGroups.size === 0 && groupsForScope.length > 0) {
      dashState.expandedGroups.add(groupsForScope[0].group_id);
    }
  }

  const canExportPdf = ctx.user.is_admin || ctx.user.is_supervisor;
  const completedCount = counts.passed + counts.failed + counts.not_testable;
  const pct = counts.total > 0 ? Math.round((completedCount / counts.total) * 100) : 0;

  const statusChips = [
    ["all", "Vše"],
    ["overdue", `Po termínu (${counts.overdue})`],
    ["blockers", `Blokery (${counts.blockers})`],
    ["conflicts", `Rozpory (${counts.conflicts})`],
    ["pending", `Neprovedené (${counts.pending})`],
    ["failed", `Neúspěšné (${counts.failed})`],
    ["not_testable", `Nelze otestovat (${counts.not_testable})`],
    ["passed", `Úspěšné (${counts.passed})`],
  ];

  const groupsHtml = groupsForScope
    .map((g) => {
      const filteredRows = g.rows.filter((r) => matchesStatusFilter(r.item, dashState.statusFilter));
      if (dashState.statusFilter !== "all" && filteredRows.length === 0) {
        return "";
      }
      const isExpanded = dashState.statusFilter !== "all" || dashState.expandedGroups.has(g.group_id);
      const leadName = g.lead_tester ? g.lead_tester.full_name : "Nenastaveno";
      const depNames = g.deputies.length ? g.deputies.map((u) => u.full_name).join(", ") : "—";

      const rowsHtml = filteredRows
        .map(({ item, source_label, inc_items }) => {
          const who = item.is_blind_hidden
            ? `<span class="tiny muted">1/2 dokončeno (skryto)</span>`
            : item.executions.length > 0
              ? item.executions
                  .map(
                    (e) =>
                      `<div class="tiny">${item.double_check_enabled ? `S${e.slot}: ` : ""}${esc(e.executed_by ? e.executed_by.full_name : "—")} <span class="muted num">(${esc(e.executed_at_cz)})</span></div>`
                  )
                  .join("")
              : `<span class="tiny muted">—</span>`;

          const notePreview = item.is_blind_hidden
            ? `<span class="tiny muted">Výsledek a poznámka jsou do 2. potvrzení skryté.</span>`
            : `${item.effective_hd_link ? `<div class="tiny">HD: ${renderHdLink(item.effective_hd_link)}</div>` : ""}${item.effective_note ? `<div class="tiny muted" style="max-width:260px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="${esc(item.effective_note)}">${esc(item.effective_note)}</div>` : ""}`;

          const incTrail =
            dashState.scopeFilter === "combined" && inc_items.length > 0
              ? `<div class="tiny muted" style="margin-top:2px;">Přírůstky: ${inc_items
                  .map((ii) => `v${esc(ii.version_number)} (${esc(ii.effective_status_label)})`)
                  .join(", ")}</div>`
              : "";

          return `
            <tr class="row-clickable ${item.is_overdue ? "row-overdue" : ""}" data-open-vs="${item.id}">
              <td>
                <div style="font-weight:600; color:var(--navy);">${esc(item.scenario_title)}</div>
                <div style="display:flex; flex-wrap:wrap; gap:4px; margin-top:3px;">
                  <span class="badge ${item.version_kind === "incremental" ? "badge-version-inc" : "badge-not_testable"}">${esc(source_label)}</span>
                  ${item.double_check_enabled ? `<span class="badge badge-dc">Dvojí kontrola ${item.completed_slots}/2</span>` : ""}
                  ${item.is_overdue ? `<span class="badge badge-overdue">Po termínu</span>` : ""}
                  ${item.scenario_is_archived ? `<span class="badge badge-not_testable">Archiv</span>` : ""}
                </div>
                ${incTrail}
              </td>
              <td>${statusBadge(item.effective_status, item.effective_status_label, item.effective_is_blocker)}</td>
              <td>${who}</td>
              <td>${notePreview}</td>
              <td class="right"><span class="btn btn-ghost btn-xs">Detail →</span></td>
            </tr>
          `;
        })
        .join("");

      return `
        <div class="group-block">
          <button class="group-summary-row ${g.counts.overdue > 0 ? "has-overdue" : ""}" data-toggle-group="${g.group_id}">
            <div>
              <div class="group-title-line">
                <span class="caret ${isExpanded ? "open" : ""}">▸</span>
                <strong>${esc(g.group_name)}</strong>
                ${g.counts.overdue > 0 ? `<span class="badge badge-overdue">${g.counts.overdue} po termínu</span>` : ""}
                ${g.counts.blockers > 0 ? `<span class="badge badge-blocker">${g.counts.blockers} blokr</span>` : ""}
                ${g.counts.conflicts > 0 ? `<span class="badge badge-conflict">${g.counts.conflicts} rozpor</span>` : ""}
              </div>
              <div class="group-meta-line">Hlavní: ${esc(leadName)} · Zástup: ${esc(depNames)}</div>
            </div>
            <div>
              ${renderProgressBar(g.counts)}
              <div class="tiny muted num" style="margin-top:4px;">${g.counts.passed + g.counts.failed + g.counts.not_testable} / ${g.counts.total} dokončeno</div>
            </div>
            <div class="group-count-pills num">
              <span class="badge badge-passed" title="Úspěšné">${g.counts.passed}</span>
              <span class="badge badge-failed" title="Neúspěšné">${g.counts.failed}</span>
              <span class="badge badge-pending" title="Neprovedené">${g.counts.pending}</span>
              <span class="badge badge-not_testable" title="Nelze otestovat">${g.counts.not_testable}</span>
            </div>
            <span class="tiny muted">${isExpanded ? "Skrýt" : "Rozbalit"}</span>
          </button>
          ${
            isExpanded
              ? `<div class="group-body table-wrap">
                   <table class="data-table">
                     <thead>
                       <tr>
                         <th>Scénář</th>
                         <th>Výsledek</th>
                         <th>Provedl a čas</th>
                         <th>HD odkaz / Poznámka</th>
                         <th class="right"></th>
                       </tr>
                     </thead>
                     <tbody>${rowsHtml}</tbody>
                   </table>
                 </div>`
              : ""
          }
        </div>
      `;
    })
    .filter(Boolean)
    .join("");

  container.innerHTML = `
    <div class="page-header">
      <div>
        <div style="display:flex; align-items:center; gap:9px; flex-wrap:wrap;">
          <h1>Hlavní verze ${esc(mainV.version_number)}</h1>
          ${versionStatusBadge(mainV.status, mainV.status_label)}
          ${incVs.length ? `<span class="badge badge-version-inc">+ ${incVs.length} přírůstkov${incVs.length === 1 ? "á" : incVs.length < 5 ? "é" : "ých"}</span>` : ""}
        </div>
        <p class="page-header-sub num">
          Založeno: ${esc(mainV.created_at_cz)} · Termín (2 dny): <strong>${esc(mainV.due_at_cz)}</strong>
          ${mainV.note ? ` · ${esc(mainV.note)}` : ""}
        </p>
      </div>
      <div class="header-actions">
        ${canExportPdf ? `<a class="btn btn-navy" href="/api/versions/${mainV.id}/report.pdf" target="_blank" rel="noopener">Exportovat PDF report</a>` : ""}
        ${ctx.user.is_admin ? `<button class="btn" id="dash-go-versions">Spravovat verze</button>` : ""}
        <button class="btn btn-ghost" id="dash-refresh">Obnovit</button>
      </div>
    </div>

    ${
      mainV.status === "deployed" && mainV.approved_by
        ? `<div class="banner banner-ok">
             <div>
               <strong>Verze byla označena za nasazenou a je uzamčená.</strong>
               Schválil(a): <strong>${esc(mainV.approved_by)}</strong> · Datum schválení: <strong class="num">${esc(mainV.approved_at_cz || mainV.approved_at)}</strong>
             </div>
           </div>`
        : ""
    }

    ${
      counts.overdue > 0
        ? `<div class="banner banner-warn">
             <div><strong>Upozornění na termín:</strong> ${counts.overdue} ${counts.overdue === 1 ? "scénář nebyl proveden" : counts.overdue < 5 ? "scénáře nebyly provedeny" : "scénářů nebylo provedeno"} do 2 dnů od založení verze.</div>
             <button class="btn btn-sm" id="btn-show-overdue">Zobrazit jen po termínu</button>
           </div>`
        : ""
    }

    ${
      counts.conflicts > 0
        ? `<div class="banner banner-err">
             <div><strong>Otevřené rozpory dvojí kontroly:</strong> ${counts.conflicts} ${counts.conflicts === 1 ? "scénář čeká" : "scénáře čekají"} na rozhodnutí hlavního testera nebo oficiálního zástupu.</div>
             <button class="btn btn-danger-outline btn-sm" id="btn-show-conflicts">Filtrovat rozpory</button>
           </div>`
        : ""
    }

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Dokončeno</div>
        <div class="kpi-value">${pct}%</div>
        <div class="kpi-sub num">${completedCount} z ${counts.total} scénářů</div>
      </div>
      <div class="kpi-card is-ok">
        <div class="kpi-label">Úspěšné</div>
        <div class="kpi-value">${counts.passed}</div>
        <div class="kpi-sub">Potvrzeno v pořádku</div>
      </div>
      <div class="kpi-card ${counts.blockers > 0 || counts.failed > 0 ? "is-err" : ""}">
        <div class="kpi-label">Neúspěšné</div>
        <div class="kpi-value">${counts.failed}</div>
        <div class="kpi-sub num">z toho blokery: <strong>${counts.blockers}</strong></div>
      </div>
      <div class="kpi-card ${counts.overdue > 0 ? "is-warn" : ""}">
        <div class="kpi-label">Neprovedené</div>
        <div class="kpi-value">${counts.pending}</div>
        <div class="kpi-sub num">po termínu: <strong>${counts.overdue}</strong> · 2. kontr.: ${counts.blind_waiting}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Nelze otestovat</div>
        <div class="kpi-value">${counts.not_testable}</div>
        <div class="kpi-sub">Mimo dosah / nedostupné</div>
      </div>
    </div>

    <div class="card card-pad" style="display:flex; flex-direction:column; gap:12px;">
      <div class="filter-bar">
        <div class="chip-group" role="tablist" aria-label="Výběr pohledu verze">
          <button class="chip ${dashState.scopeFilter === "combined" ? "active" : ""}" data-scope="combined">
            Souhrn (v${esc(mainV.version_number)}${incVs.length ? ` + ${incVs.map((v) => "v" + esc(v.version_number)).join(", ")}` : ""})
          </button>
          <button class="chip ${dashState.scopeFilter === String(mainV.id) ? "active" : ""}" data-scope="${mainV.id}">
            Hlavní v${esc(mainV.version_number)}
          </button>
          ${incVs
            .map(
              (iv) => `
              <button class="chip ${dashState.scopeFilter === String(iv.id) ? "active" : ""}" data-scope="${iv.id}">
                Přírůstková v${esc(iv.version_number)} (${esc(iv.status_label)})
              </button>`
            )
            .join("")}
        </div>
        ${renderProgressBar(counts)}
      </div>
      <div class="chip-group">
        ${statusChips
          .map(
            ([k, lbl]) => `
            <button class="chip ${dashState.statusFilter === k ? "active" : ""}" data-sfilter="${k}">${esc(lbl)}</button>`
          )
          .join("")}
      </div>
    </div>

    <div style="display:flex; flex-direction:column; gap:10px;">
      ${groupsHtml || `<div class="card empty-state"><h3>Žádné scénáře neodpovídají zvolenému filtru</h3><button class="btn btn-sm" id="btn-reset-filter">Zobrazit všechny scénáře</button></div>`}
    </div>

    <div class="tiny muted" style="text-align:center;">
      Dashboard zobrazuje výhradně aktuální hlavní verzi NIS Chameleon včetně jejích přírůstkových verzí. Historie starších hlavních verzí se zde nezobrazuje.
    </div>
  `;

  container.querySelector("#dash-refresh").addEventListener("click", () => renderDashboard(container, ctx));
  const goV = container.querySelector("#dash-go-versions");
  if (goV) goV.addEventListener("click", () => ctx.navigate("versions"));

  const btnOv = container.querySelector("#btn-show-overdue");
  if (btnOv) {
    btnOv.addEventListener("click", () => {
      dashState.statusFilter = "overdue";
      renderDashboard(container, ctx);
    });
  }
  const btnCf = container.querySelector("#btn-show-conflicts");
  if (btnCf) {
    btnCf.addEventListener("click", () => {
      dashState.statusFilter = "conflicts";
      renderDashboard(container, ctx);
    });
  }
  const btnRs = container.querySelector("#btn-reset-filter");
  if (btnRs) {
    btnRs.addEventListener("click", () => {
      dashState.statusFilter = "all";
      renderDashboard(container, ctx);
    });
  }

  container.querySelectorAll("[data-scope]").forEach((btn) => {
    btn.addEventListener("click", () => {
      dashState.scopeFilter = btn.dataset.scope;
      renderDashboard(container, ctx);
    });
  });

  container.querySelectorAll("[data-sfilter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      dashState.statusFilter = btn.dataset.sfilter;
      renderDashboard(container, ctx);
    });
  });

  container.querySelectorAll("[data-toggle-group]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const gid = Number(btn.dataset.toggleGroup);
      if (dashState.expandedGroups.has(gid)) dashState.expandedGroups.delete(gid);
      else dashState.expandedGroups.add(gid);
      renderDashboard(container, ctx);
    });
  });

  container.querySelectorAll("[data-open-vs]").forEach((row) => {
    row.addEventListener("click", async () => {
      const vsId = Number(row.dataset.openVs);
      try {
        await openScenarioDrawer(vsId, ctx, () => renderDashboard(container, ctx));
      } catch (err) {
        toast(err.message, "err");
      }
    });
  });
}
