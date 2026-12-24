import { api } from "../api.js";
import {
  esc,
  openModal,
  statusBadge,
  toast,
  todayIsoDate,
  userOptionsHtml,
  versionKindBadge,
  versionStatusBadge,
} from "../ui.js";

function openCreateMainModal(onCreated) {
  openModal({
    title: "Založit hlavní verzi",
    bodyHtml: `
      <div class="banner banner-info small">Hlavní verze automaticky zahrne všechny aktivní skupiny a scénáře. Termín testování je 2 dny od založení.</div>
      <div id="vm-err"></div>
      <div class="field">
        <label for="vm-num">Třímístné číslo verze *</label>
        <input id="vm-num" class="input mono" maxlength="3" pattern="\\d{3}" placeholder="např. 680" required />
      </div>
      <div class="field">
        <label for="vm-note">Poznámka k verzi</label>
        <textarea id="vm-note" class="textarea" placeholder="Hlavní změny dodané verze…"></textarea>
      </div>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-primary" id="vm-save">Založit hlavní verzi</button>`,
    onMount(root, close) {
      root.querySelector("#vm-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#vm-err");
        errBox.innerHTML = "";
        const version_number = root.querySelector("#vm-num").value.trim();
        const note = root.querySelector("#vm-note").value.trim();
        try {
          const res = await api.post("/api/versions", { version_number, kind: "main", note });
          toast(`Hlavní verze ${res.version.version_number} založena (${res.version.scenario_count} scénářů).`, "ok");
          close();
          await onCreated();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

function openCreateIncrementalModal(openMains, onCreated) {
  if (openMains.length === 0) {
    toast("Nejdříve musí být otevřena hlavní verze.", "err");
    return;
  }

  openModal({
    title: "Založit přírůstkovou verzi (oprava blokrů / urgentní oprava)",
    large: true,
    bodyHtml: `
      <div id="vi-err"></div>
      <div class="form-grid">
        <div class="field">
          <label for="vi-parent">Nadřazená otevřená hlavní verze *</label>
          <select id="vi-parent" class="select">
            ${openMains.map((m) => `<option value="${m.id}">Hlavní v${esc(m.version_number)} (${m.counts.blockers} blokr${m.counts.blockers === 1 ? "" : m.counts.blockers < 5 ? "y" : "ů"})</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label for="vi-num">Třímístné číslo přírůstkové verze *</label>
          <input id="vi-num" class="input mono" maxlength="3" pattern="\\d{3}" placeholder="např. 681" required />
        </div>
      </div>
      <div class="field">
        <label for="vi-note">Poznámka k opravě dodavatele</label>
        <textarea id="vi-note" class="textarea" style="min-height:60px;" placeholder="Odkazy na řešené blokery nebo důvod urgentní opravy…"></textarea>
      </div>
      <div class="field">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
          <span class="field-label">Výběr skupin a scénářů k otestování (blokery jsou předvyplněny)</span>
          <span class="tiny muted" id="vi-sel-count">Načítám…</span>
        </div>
        <div id="vi-prefill-box" style="display:flex; flex-direction:column; gap:8px; max-height:310px; overflow-y:auto;"></div>
      </div>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-primary" id="vi-save">Založit přírůstkovou verzi</button>`,
    onMount(root, close) {
      const parentSel = root.querySelector("#vi-parent");
      const box = root.querySelector("#vi-prefill-box");
      const countLbl = root.querySelector("#vi-sel-count");

      const updateCount = () => {
        const n = root.querySelectorAll("input[name='vi-sid']:checked").length;
        countLbl.textContent = `Vybráno scénářů: ${n}`;
      };

      const loadPrefill = async () => {
        box.innerHTML = `<div class="small muted">Načítám blokery z hlavní verze…</div>`;
        try {
          const data = await api.get(`/api/versions/${parentSel.value}/incremental-prefill`);
          box.innerHTML = data.groups
            .map(
              (g) => `
              <div class="scope-group">
                <div class="scope-group-head">
                  <span>${esc(g.name)}</span>
                  <div style="display:flex; gap:6px; align-items:center;">
                    ${g.preselected_count > 0 ? `<span class="badge badge-blocker">${g.preselected_count} blokr</span>` : ""}
                    <button type="button" class="btn btn-ghost btn-xs" data-grp-all="${g.id}">Vše</button>
                    <button type="button" class="btn btn-ghost btn-xs" data-grp-none="${g.id}">Nic</button>
                  </div>
                </div>
                <div class="scope-scenario-list">
                  ${g.scenarios
                    .map(
                      (s) => `
                      <div class="scope-scenario-row">
                        <label class="checkbox-row">
                          <input type="checkbox" name="vi-sid" data-grp-id="${g.id}" value="${s.id}" ${s.preselected ? "checked" : ""} />
                          <span>${esc(s.title)}</span>
                        </label>
                        <div style="display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end;">
                          ${s.main_status ? statusBadge(s.main_status, s.main_status_label, s.main_is_blocker) : ""}
                          ${s.in_open_incrementals.length ? `<span class="badge badge-version-inc">již v ${s.in_open_incrementals.map((n) => "v" + esc(n)).join(", ")}</span>` : ""}
                        </div>
                      </div>`
                    )
                    .join("")}
                </div>
              </div>`
            )
            .join("");

          box.querySelectorAll("input[name='vi-sid']").forEach((c) => c.addEventListener("change", updateCount));
          box.querySelectorAll("[data-grp-all]").forEach((b) =>
            b.addEventListener("click", () => {
              box.querySelectorAll(`input[data-grp-id='${b.dataset.grpAll}']`).forEach((c) => (c.checked = true));
              updateCount();
            })
          );
          box.querySelectorAll("[data-grp-none]").forEach((b) =>
            b.addEventListener("click", () => {
              box.querySelectorAll(`input[data-grp-id='${b.dataset.grpNone}']`).forEach((c) => (c.checked = false));
              updateCount();
            })
          );
          updateCount();
        } catch (err) {
          box.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      };

      parentSel.addEventListener("change", loadPrefill);
      loadPrefill();

      root.querySelector("#vi-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#vi-err");
        errBox.innerHTML = "";
        const version_number = root.querySelector("#vi-num").value.trim();
        const note = root.querySelector("#vi-note").value.trim();
        const scenario_ids = Array.from(root.querySelectorAll("input[name='vi-sid']:checked")).map((c) => Number(c.value));
        try {
          const res = await api.post("/api/versions", {
            version_number,
            kind: "incremental",
            parent_version_id: Number(parentSel.value),
            note,
            scenario_ids,
          });
          toast(`Přírůstková verze ${res.version.version_number} byla založena.`, "ok");
          close();
          await onCreated();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

async function openDeployModal(v, onSaved) {
  const c = v.counts;
  const warnings = [];
  if (c.blockers > 0) warnings.push(`${c.blockers} nevyřešený blokr`);
  if (c.pending > 0) warnings.push(`${c.pending} neprovedený scénář`);
  if (c.conflicts > 0) warnings.push(`${c.conflicts} otevřený rozpor`);

  openModal({
    title: `Označit verzi ${v.version_number} za nasazenou (uzamknout)`,
    bodyHtml: `
      ${
        warnings.length
          ? `<div class="banner banner-warn small"><strong>Informace před uzamčením:</strong> Ve verzi stále existuje: ${esc(warnings.join(", "))}. Protože nasazení schvaluje náměstek pro IT ústně, můžete přesto verzi uzamknout.${v.kind === "main" ? " Případné otevřené přírůstkové verze se uzamknou také." : ""}</div>`
          : `<div class="banner banner-ok small">Po označení za nasazenou se verze${v.kind === "main" ? " (vč. jejích otevřených přírůstkových verzí)" : ""} trvale uzamkne a výsledky již nebude možné měnit.</div>`
      }
      <div id="dep-err"></div>
      <div class="field">
        <label for="dep-by">Jméno schvalovatele (např. náměstek pro IT) *</label>
        <input id="dep-by" class="input" required placeholder="např. Ing. Petr Novotný" />
      </div>
      <div class="field">
        <label for="dep-date">Datum schválení *</label>
        <input id="dep-date" class="input" type="date" required value="${todayIsoDate()}" />
      </div>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-ok" id="dep-save">Potvrdit nasazení a uzamknout</button>`,
    onMount(root, close) {
      root.querySelector("#dep-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#dep-err");
        errBox.innerHTML = "";
        const approved_by = root.querySelector("#dep-by").value.trim();
        const approved_at = root.querySelector("#dep-date").value;
        try {
          const res = await api.post(`/api/versions/${v.id}/status`, {
            status: "deployed",
            approved_by,
            approved_at,
          });
          const extra =
            res.auto_locked_incrementals && res.auto_locked_incrementals.length
              ? ` Uzamčeny i přírůstky: ${res.auto_locked_incrementals.map((n) => "v" + n).join(", ")}.`
              : "";
          toast(`Verze ${v.version_number} byla označena za nasazenou a uzamčena.${extra}`, "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

function openCloseStatusModal(v, targetStatus, onSaved) {
  const lbl = targetStatus === "rejected" ? "zamítnutou" : "staženou";
  openModal({
    title: `Označit verzi ${v.version_number} jako ${lbl}?`,
    bodyHtml: `<p class="small">Verze bude uzamčena a její výsledky již nebude možné měnit. Data zůstávají v databázi zachována.</p><div id="cl-err"></div>`,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-danger" id="cl-save">Označit jako ${lbl}</button>`,
    onMount(root, close) {
      root.querySelector("#cl-save").addEventListener("click", async () => {
        try {
          await api.post(`/api/versions/${v.id}/status`, { status: targetStatus });
          toast(`Verze ${v.version_number} označena jako ${lbl}.`, "ok");
          close();
          await onSaved();
        } catch (err) {
          root.querySelector("#cl-err").innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

async function openSettingsModal(versionId, users, onSaved) {
  const data = await api.get(`/api/versions/${versionId}/scope`);
  const v = data.version;
  const groups = data.groups.filter((g) => data.items.some((it) => it.group_id === g.id));

  openModal({
    title: `Dvojí slepá kontrola a delegace — v${v.version_number}`,
    large: true,
    bodyHtml: `
      <p class="small muted">Aktivací dvojí slepé kontroly musí test nezávisle potvrdit hlavní tester i zástup (výsledek prvního je druhému i na dashboardu skryt). Ad hoc delegát nahradí příslušný slot — i u již jednou provedeného scénáře.</p>
      <div style="display:flex; flex-direction:column; gap:10px; max-height:430px; overflow-y:auto;">
        ${groups
          .map((g) => {
            const gItems = data.items.filter((it) => it.group_id === g.id);
            return `
              <div class="scope-group">
                <div class="scope-group-head" style="flex-wrap:wrap; gap:8px;">
                  <span>${esc(g.name)} (${gItems.length} scénářů)</span>
                  <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                    <label class="checkbox-row tiny">
                      <input type="checkbox" id="vgs-dc-${g.id}" ${g.double_check_enabled ? "checked" : ""} />
                      Dvojí kontrola (celá skupina)
                    </label>
                    <button type="button" class="btn btn-navy btn-xs" data-save-vgs="${g.id}">Použít na skupinu</button>
                  </div>
                </div>
                <div class="scope-scenario-list">
                  <div class="form-grid" style="padding:4px 0 8px; border-bottom:1px solid var(--border);">
                    <div class="field">
                      <label class="tiny">Skupinový delegát (slot 1 — hlavní)</label>
                      <select class="select" id="vgs-s1-${g.id}">${userOptionsHtml(users, g.slot1_delegate_user_id, "— Výchozí —")}</select>
                    </div>
                    <div class="field">
                      <label class="tiny">Skupinový delegát (slot 2 — zástup)</label>
                      <select class="select" id="vgs-s2-${g.id}">${userOptionsHtml(users, g.slot2_delegate_user_id, "— Výchozí —")}</select>
                    </div>
                  </div>
                  ${gItems
                    .map(
                      (it) => `
                      <div style="display:grid; grid-template-columns:1.5fr auto 1fr 1fr auto; gap:6px; align-items:center; padding:4px 0; border-bottom:1px solid var(--border); font-size:0.79rem;">
                        <div>
                          <strong>${esc(it.scenario_title)}</strong>
                          <span class="tiny muted" style="display:block;">Dokončeno slotů: ${it.completed_slots}/${it.required_slots}</span>
                        </div>
                        <label class="checkbox-row tiny" title="Dvojí slepá kontrola">
                          <input type="checkbox" id="vs-dc-${it.id}" ${it.double_check_enabled ? "checked" : ""} />
                          2×
                        </label>
                        <select class="select" style="padding:4px 6px; font-size:0.76rem;" id="vs-s1-${it.id}">${userOptionsHtml(users, it.slot1_delegate_own ? it.slot1_delegate_own.id : null, "S1 výchozí")}</select>
                        <select class="select" style="padding:4px 6px; font-size:0.76rem;" id="vs-s2-${it.id}">${userOptionsHtml(users, it.slot2_delegate_own ? it.slot2_delegate_own.id : null, "S2 výchozí")}</select>
                        <button type="button" class="btn btn-xs" data-save-vs="${it.id}">Uložit</button>
                      </div>`
                    )
                    .join("")}
                </div>
              </div>
            `;
          })
          .join("")}
      </div>
    `,
    footerHtml: `<button class="btn" data-close="1">Zavřít</button>`,
    onMount(root, close) {
      root.querySelectorAll("[data-save-vgs]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const gid = Number(btn.dataset.saveVgs);
          const dc = root.querySelector(`#vgs-dc-${gid}`).checked;
          const s1 = root.querySelector(`#vgs-s1-${gid}`).value;
          const s2 = root.querySelector(`#vgs-s2-${gid}`).value;
          try {
            await api.put(`/api/versions/${versionId}/groups/${gid}/settings`, {
              double_check_enabled: dc,
              slot1_delegate_user_id: s1 ? Number(s1) : null,
              slot2_delegate_user_id: s2 ? Number(s2) : null,
            });
            toast("Skupinové nastavení dvojí kontroly a delegace bylo uloženo.", "ok");
            close();
            await onSaved();
            await openSettingsModal(versionId, users, onSaved);
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });

      root.querySelectorAll("[data-save-vs]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const vsId = Number(btn.dataset.saveVs);
          const dc = root.querySelector(`#vs-dc-${vsId}`).checked;
          const s1 = root.querySelector(`#vs-s1-${vsId}`).value;
          const s2 = root.querySelector(`#vs-s2-${vsId}`).value;
          try {
            await api.put(`/api/version-scenarios/${vsId}/settings`, {
              double_check_enabled: dc,
              slot1_delegate_user_id: s1 ? Number(s1) : null,
              slot2_delegate_user_id: s2 ? Number(s2) : null,
            });
            toast("Nastavení scénáře bylo uloženo.", "ok");
            await onSaved();
          } catch (err) {
            toast(err.message, "err");
          }
        });
      });
    },
  });
}

async function openEditScopeModal(versionId, onSaved) {
  const data = await api.get(`/api/versions/${versionId}/scope`);
  const v = data.version;

  openModal({
    title: `Upravit rozsah přírůstkové verze v${v.version_number}`,
    large: true,
    bodyHtml: `
      <div id="sc-scope-err"></div>
      <p class="small muted">Scénáře, které již obsahují zaznamenaný test, nelze odebrat.</p>
      <div style="display:flex; flex-direction:column; gap:8px; max-height:360px; overflow-y:auto;">
        ${data.groups
          .map(
            (g) => `
            <div class="scope-group">
              <div class="scope-group-head">${esc(g.name)}</div>
              <div class="scope-scenario-list">
                ${g.scenarios
                  .map(
                    (s) => `
                    <div class="scope-scenario-row">
                      <label class="checkbox-row">
                        <input type="checkbox" name="ed-sid" value="${s.id}" ${s.selected ? "checked" : ""} ${s.has_executions ? "disabled" : ""} />
                        <span>${esc(s.title)}</span>
                      </label>
                      ${s.has_executions ? `<span class="badge badge-passed">Již otestováno</span>` : ""}
                    </div>`
                  )
                  .join("")}
              </div>
            </div>`
          )
          .join("")}
      </div>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-primary" id="save-scope">Uložit rozsah</button>`,
    onMount(root, close) {
      root.querySelector("#save-scope").addEventListener("click", async () => {
        const ids = Array.from(root.querySelectorAll("input[name='ed-sid']:checked")).map((c) => Number(c.value));
        try {
          await api.put(`/api/versions/${versionId}/scope`, { scenario_ids: ids });
          toast("Rozsah přírůstkové verze byl upraven.", "ok");
          close();
          await onSaved();
        } catch (err) {
          root.querySelector("#sc-scope-err").innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

export async function renderVersions(container, ctx) {
  const [vRes, dirRes] = await Promise.all([
    api.get("/api/versions"),
    api.get("/api/users/directory"),
  ]);
  const versions = vRes.versions || [];
  const users = dirRes.users || [];
  const openVersions = versions.filter((v) => v.status === "open");
  const closedVersions = versions.filter((v) => v.status !== "open");
  const openMains = openVersions.filter((v) => v.kind === "main");

  const reload = async () => {
    await ctx.refreshBadges();
    await renderVersions(container, ctx);
  };

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Správa verzí</h1>
        <p class="page-header-sub">Zakládání hlavních i přírůstkových verzí, dvojí slepá kontrola, ad hoc delegace a uzavírání/nasazení verzí.</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-primary" id="btn-new-main">+ Hlavní verze</button>
        <button class="btn btn-navy" id="btn-new-inc" ${openMains.length === 0 ? "disabled" : ""}>+ Přírůstková verze</button>
      </div>
    </div>

    <h2>Otevřené verze (${openVersions.length})</h2>
    <div class="version-list">
      ${
        openVersions.length === 0
          ? `<div class="card empty-state"><h3>Žádná otevřená verze</h3><p class="small">Založte novou hlavní verzi NIS Chameleon.</p></div>`
          : openVersions
              .map(
                (v) => `
                <article class="card card-pad" style="display:flex; flex-direction:column; gap:12px;">
                  <div class="version-card-head">
                    <div>
                      <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
                        ${versionKindBadge(v.kind, v.version_number)}
                        ${versionStatusBadge(v.status, v.status_label)}
                        ${v.parent_version_number ? `<span class="tiny muted">k hlavní verzi v${esc(v.parent_version_number)}</span>` : ""}
                        ${v.is_past_due ? `<span class="badge badge-overdue">Po 2denním termínu</span>` : ""}
                      </div>
                      <div class="tiny muted num" style="margin-top:5px;">
                        Založeno: ${esc(v.created_at_cz)} · Termín: <strong>${esc(v.due_at_cz)}</strong> · Skupin: ${v.group_count} · Scénářů: ${v.counts.total}
                      </div>
                      ${v.note ? `<div class="small" style="margin-top:5px; color:var(--text-secondary);">${esc(v.note)}</div>` : ""}
                    </div>
                    <div class="header-actions">
                      <button class="btn btn-sm" data-dc-settings="${v.id}">Dvojí kontrola &amp; delegace</button>
                      ${v.kind === "incremental" ? `<button class="btn btn-sm" data-edit-scope="${v.id}">Upravit rozsah</button>` : ""}
                      <a class="btn btn-sm" href="/api/versions/${v.kind === "incremental" && v.parent_version_id ? v.parent_version_id : v.id}/report.pdf" target="_blank" rel="noopener">PDF report</a>
                    </div>
                  </div>
                  <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; padding-top:8px; border-top:1px solid var(--border);">
                    <div style="display:flex; gap:6px; flex-wrap:wrap;">
                      <span class="badge badge-passed">Úspěšné: ${v.counts.passed}</span>
                      <span class="badge badge-failed">Neúspěšné: ${v.counts.failed}</span>
                      ${v.counts.blockers ? `<span class="badge badge-blocker">Blokery: ${v.counts.blockers}</span>` : ""}
                      <span class="badge badge-pending">Neprovedené: ${v.counts.pending}</span>
                      ${v.counts.conflicts ? `<span class="badge badge-conflict">Rozpory: ${v.counts.conflicts}</span>` : ""}
                      <span class="badge badge-not_testable">Nelze: ${v.counts.not_testable}</span>
                    </div>
                    <div class="header-actions">
                      <button class="btn btn-ok btn-sm" data-deploy="${v.id}">Označit jako nasazenou</button>
                      <button class="btn btn-danger-outline btn-sm" data-reject="${v.id}">Zamítnout</button>
                      <button class="btn btn-sm" data-withdraw="${v.id}">Stáhnout</button>
                    </div>
                  </div>
                </article>`
              )
              .join("")
      }
    </div>

    <h2 style="margin-top:8px;">Uzavřené a archivované verze (${closedVersions.length})</h2>
    <div class="card table-wrap">
      ${
        closedVersions.length === 0
          ? `<div class="card-pad small muted">Zatím nebyly uzavřeny žádné verze.</div>`
          : `<table class="data-table">
               <thead>
                 <tr>
                   <th>Verze</th>
                   <th>Stav</th>
                   <th>Založeno / Uzamčeno</th>
                   <th>Schválení nasazení</th>
                   <th>Výsledky</th>
                   <th class="right">Report</th>
                 </tr>
               </thead>
               <tbody>
                 ${closedVersions
                   .map(
                     (v) => `
                     <tr>
                       <td>
                         ${versionKindBadge(v.kind, v.version_number)}
                         ${v.parent_version_number ? `<div class="tiny muted" style="margin-top:2px;">k v${esc(v.parent_version_number)}</div>` : ""}
                       </td>
                       <td>${versionStatusBadge(v.status, v.status_label)}</td>
                       <td class="tiny num">${esc(v.created_at_cz)}<br/><span class="muted">Uzamčeno: ${esc(v.locked_at_cz || "—")}</span></td>
                       <td class="tiny">${v.approved_by ? `<strong>${esc(v.approved_by)}</strong><br/>${esc(v.approved_at_cz || v.approved_at)}` : "—"}</td>
                       <td class="tiny num">✓ ${v.counts.passed} · ✕ ${v.counts.failed} (${v.counts.blockers} bl.) · ⊘ ${v.counts.not_testable} · … ${v.counts.pending}</td>
                       <td class="right"><a class="btn btn-ghost btn-xs" href="/api/versions/${v.kind === "incremental" && v.parent_version_id ? v.parent_version_id : v.id}/report.pdf" target="_blank" rel="noopener">PDF →</a></td>
                     </tr>`
                   )
                   .join("")}
               </tbody>
             </table>`
      }
    </div>
  `;

  container.querySelector("#btn-new-main").addEventListener("click", () => openCreateMainModal(reload));
  container.querySelector("#btn-new-inc").addEventListener("click", () => openCreateIncrementalModal(openMains, reload));

  container.querySelectorAll("[data-dc-settings]").forEach((b) =>
    b.addEventListener("click", () => openSettingsModal(Number(b.dataset.dcSettings), users, reload))
  );
  container.querySelectorAll("[data-edit-scope]").forEach((b) =>
    b.addEventListener("click", () => openEditScopeModal(Number(b.dataset.editScope), reload))
  );
  container.querySelectorAll("[data-deploy]").forEach((b) =>
    b.addEventListener("click", () => {
      const v = versions.find((x) => x.id === Number(b.dataset.deploy));
      if (v) openDeployModal(v, reload);
    })
  );
  container.querySelectorAll("[data-reject]").forEach((b) =>
    b.addEventListener("click", () => {
      const v = versions.find((x) => x.id === Number(b.dataset.reject));
      if (v) openCloseStatusModal(v, "rejected", reload);
    })
  );
  container.querySelectorAll("[data-withdraw]").forEach((b) =>
    b.addEventListener("click", () => {
      const v = versions.find((x) => x.id === Number(b.dataset.withdraw));
      if (v) openCloseStatusModal(v, "withdrawn", reload);
    })
  );
}
