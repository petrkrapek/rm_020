import { api } from "../api.js";
import { esc, openModal, toast, userOptionsHtml } from "../ui.js";

const catalogState = {
  includeArchived: false,
};

function openGroupModal(existing, testers, onSaved) {
  const isEdit = Boolean(existing);
  const depIds = new Set(existing ? existing.deputies.map((d) => d.id) : []);

  openModal({
    title: isEdit ? `Upravit skupinu: ${existing.name}` : "Nová testovací skupina",
    bodyHtml: `
      <div id="grp-err"></div>
      <div class="field">
        <label for="grp-name">Název skupiny *</label>
        <input id="grp-name" class="input" required value="${esc(existing ? existing.name : "")}" placeholder="např. Příjem a evidence pacientů" />
      </div>
      <div class="field">
        <label for="grp-desc">Popis</label>
        <textarea id="grp-desc" class="textarea" placeholder="Stručný popis oblasti testování…">${esc(existing ? existing.description : "")}</textarea>
      </div>
      <div class="form-grid">
        <div class="field">
          <label for="grp-lead">Hlavní tester</label>
          <select id="grp-lead" class="select">${userOptionsHtml(testers, existing && existing.lead_tester ? existing.lead_tester.id : null, "— Vybrat hlavního testera —")}</select>
        </div>
        <div class="field">
          <label for="grp-order">Pořadí řazení</label>
          <input id="grp-order" class="input" type="number" value="${existing ? existing.sort_order : 10}" />
        </div>
      </div>
      <div class="field">
        <span class="field-label">Zástupové hlavního testera (mohou testovat kdykoli)</span>
        <div style="display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:6px; padding:10px; border:1px solid var(--border); border-radius:var(--radius-sm); background:var(--surface-alt); max-height:190px; overflow-y:auto;">
          ${testers.length === 0 ? `<div class="tiny muted">Zatím nejsou založeni žádní testeři.</div>` : testers
            .map(
              (t) => `
              <label class="checkbox-row">
                <input type="checkbox" name="grp-dep" value="${t.id}" ${depIds.has(t.id) ? "checked" : ""} />
                <span>${esc(t.full_name)} <span class="tiny muted">(@${esc(t.username)})</span></span>
              </label>`
            )
            .join("")}
        </div>
        <div class="form-hint">Hlavní tester nemůže být zároveň označen jako zástup téže skupiny.</div>
      </div>
    `,
    footerHtml: `
      <button class="btn" data-close="1">Zrušit</button>
      <button class="btn btn-primary" id="grp-save">${isEdit ? "Uložit skupinu" : "Založit skupinu"}</button>
    `,
    onMount(root, close) {
      root.querySelector("#grp-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#grp-err");
        errBox.innerHTML = "";
        const name = root.querySelector("#grp-name").value.trim();
        const description = root.querySelector("#grp-desc").value.trim();
        const leadVal = root.querySelector("#grp-lead").value;
        const sortOrder = Number(root.querySelector("#grp-order").value) || 0;
        const deputyIds = Array.from(root.querySelectorAll("input[name='grp-dep']:checked")).map((c) => Number(c.value));
        if (!name) {
          errBox.innerHTML = `<div class="form-error">Název skupiny je povinný.</div>`;
          return;
        }
        try {
          if (isEdit) {
            await api.patch(`/api/groups/${existing.id}`, {
              name,
              description,
              lead_tester_id: leadVal ? Number(leadVal) : null,
              lead_tester_set: true,
              deputy_ids: deputyIds,
              sort_order: sortOrder,
            });
            toast("Skupina a matice testerů byly uloženy.", "ok");
          } else {
            await api.post("/api/groups", {
              name,
              description,
              lead_tester_id: leadVal ? Number(leadVal) : null,
              deputy_ids: deputyIds,
              sort_order: sortOrder,
            });
            toast("Nová skupina byla založena.", "ok");
          }
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

function openScenarioModal(group, existing, onSaved) {
  const isEdit = Boolean(existing);
  openModal({
    title: isEdit ? "Upravit testovací scénář" : `Nový scénář — ${group.name}`,
    bodyHtml: `
      ${!isEdit ? `<div class="banner banner-info small">Scénář přidaný během testování automaticky vstoupí do všech aktuálně otevřených hlavních verzí (vč. nastavení dvojí kontroly skupiny).</div>` : ""}
      <div id="sc-err"></div>
      <div class="field">
        <label for="sc-title">Název scénáře *</label>
        <input id="sc-title" class="input" required value="${esc(existing ? existing.title : "")}" placeholder="např. Založení nové hospitalizace" />
      </div>
      <div class="field">
        <label for="sc-desc">Popis</label>
        <textarea id="sc-desc" class="textarea" placeholder="Cíl testu a kontext…">${esc(existing ? existing.description : "")}</textarea>
      </div>
      <div class="field">
        <label for="sc-steps">Kroky</label>
        <textarea id="sc-steps" class="textarea" style="min-height:100px;" placeholder="1. Otevřít modul…&#10;2. Vyplnit údaje…&#10;3. Potvrdit…">${esc(existing ? existing.steps : "")}</textarea>
      </div>
      <div class="field">
        <label for="sc-exp">Očekávaný výsledek</label>
        <textarea id="sc-exp" class="textarea" placeholder="Jak má systém reagovat…">${esc(existing ? existing.expected_result : "")}</textarea>
      </div>
      <div class="field" style="max-width:160px;">
        <label for="sc-order">Pořadí řazení</label>
        <input id="sc-order" class="input" type="number" value="${existing ? existing.sort_order : (group.scenarios.length + 1) * 10}" />
      </div>
    `,
    footerHtml: `
      <button class="btn" data-close="1">Zrušit</button>
      <button class="btn btn-primary" id="sc-save">${isEdit ? "Uložit scénář" : "Přidat scénář"}</button>
    `,
    onMount(root, close) {
      root.querySelector("#sc-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#sc-err");
        errBox.innerHTML = "";
        const payload = {
          title: root.querySelector("#sc-title").value.trim(),
          description: root.querySelector("#sc-desc").value.trim(),
          steps: root.querySelector("#sc-steps").value.trim(),
          expected_result: root.querySelector("#sc-exp").value.trim(),
          sort_order: Number(root.querySelector("#sc-order").value) || 0,
        };
        if (!payload.title) {
          errBox.innerHTML = `<div class="form-error">Název scénáře je povinný.</div>`;
          return;
        }
        try {
          if (isEdit) {
            await api.patch(`/api/scenarios/${existing.id}`, payload);
            toast("Scénář byl upraven.", "ok");
          } else {
            const res = await api.post(`/api/groups/${group.id}/scenarios`, payload);
            const cnt = (res.added_to_open_main_versions || []).length;
            toast(
              cnt > 0
                ? `Scénář přidán a zařazen do ${cnt} otevřené hlavní verze.`
                : "Scénář byl přidán do skupiny.",
              "ok"
            );
          }
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

export async function renderCatalog(container, ctx) {
  const isAdmin = ctx.user.is_admin;
  const [groupsRes, dirRes] = await Promise.all([
    api.get(`/api/groups?include_archived=${isAdmin && catalogState.includeArchived ? "1" : "0"}`),
    api.get("/api/users/directory"),
  ]);
  const groups = groupsRes.groups || [];
  const testers = (dirRes.users || []).filter((u) => u.is_tester);

  const reload = async () => {
    await ctx.refreshBadges();
    await renderCatalog(container, ctx);
  };

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Skupiny a testovací scénáře</h1>
        <p class="page-header-sub">
          Matice hlavních testerů a zástupů pro NIS Chameleon.
          ${isAdmin ? "Smazaný scénář se archivuje — výsledky předchozích verzí zůstávají." : "Do skupin, kde jste hlavním testerem nebo zástupcem, můžete přidávat nové scénáře (mazat je může pouze administrátor)."}
        </p>
      </div>
      <div class="header-actions">
        ${
          isAdmin
            ? `<label class="checkbox-row small" style="margin-right:6px;">
                 <input type="checkbox" id="toggle-archived" ${catalogState.includeArchived ? "checked" : ""} />
                 Zobrazit archivované
               </label>
               <button class="btn btn-primary" id="btn-new-group">+ Nová skupina</button>`
            : ""
        }
      </div>
    </div>

    ${
      groups.length === 0
        ? `<div class="card empty-state"><h3>Zatím nejsou založeny žádné testovací skupiny</h3></div>`
        : groups
            .map((g) => {
              const leadName = g.lead_tester ? g.lead_tester.full_name : "Nenastaveno";
              const depNames = g.deputies.length ? g.deputies.map((u) => u.full_name).join(", ") : "Žádní zástupové";
              return `
                <section class="card" style="${g.is_archived ? "opacity:0.72;" : ""}">
                  <div class="card-header">
                    <div>
                      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                        <h2>${esc(g.name)}</h2>
                        <span class="badge badge-not_testable">${g.scenarios.filter((s) => !s.is_archived).length} scénářů</span>
                        ${g.is_archived ? `<span class="badge badge-overdue">Archivováno</span>` : ""}
                      </div>
                      ${g.description ? `<div class="small muted" style="margin-top:2px;">${esc(g.description)}</div>` : ""}
                      <div class="small" style="margin-top:4px;">
                        <span class="muted">Hlavní tester:</span> <strong>${esc(leadName)}</strong>
                        <span class="muted" style="margin-left:10px;">Zástupové:</span> ${esc(depNames)}
                      </div>
                    </div>
                    <div class="header-actions">
                      ${g.can_add_scenario ? `<button class="btn btn-primary btn-sm" data-add-sc="${g.id}">+ Přidat scénář</button>` : ""}
                      ${isAdmin && !g.is_archived ? `<button class="btn btn-sm" data-edit-grp="${g.id}">Upravit matici</button>` : ""}
                      ${isAdmin && !g.is_archived ? `<button class="btn btn-danger-outline btn-sm" data-arch-grp="${g.id}">Archivovat</button>` : ""}
                    </div>
                  </div>
                  <div class="table-wrap">
                    ${
                      g.scenarios.length === 0
                        ? `<div class="card-pad small muted">Ve skupině zatím nejsou žádné scénáře.</div>`
                        : `<table class="data-table">
                             <thead>
                               <tr>
                                 <th style="width:32%;">Scénář</th>
                                 <th style="width:34%;">Kroky</th>
                                 <th style="width:22%;">Očekávaný výsledek</th>
                                 <th class="right">Akce</th>
                               </tr>
                             </thead>
                             <tbody>
                               ${g.scenarios
                                 .map(
                                   (s) => `
                                   <tr style="${s.is_archived ? "opacity:0.6;" : ""}">
                                     <td>
                                       <div style="font-weight:600; color:var(--navy);">
                                         ${esc(s.title)}
                                         ${s.is_archived ? `<span class="badge badge-overdue" style="margin-left:4px;">Archiv</span>` : ""}
                                       </div>
                                       ${s.description ? `<div class="tiny muted" style="margin-top:2px;">${esc(s.description)}</div>` : ""}
                                     </td>
                                     <td><div class="tiny steps-pre">${esc(s.steps || "—")}</div></td>
                                     <td><div class="tiny steps-pre">${esc(s.expected_result || "—")}</div></td>
                                     <td class="right" style="white-space:nowrap;">
                                       ${
                                         isAdmin && !s.is_archived
                                           ? `<button class="btn btn-ghost btn-xs" data-edit-sc="${g.id}:${s.id}">Upravit</button>
                                              <button class="btn btn-danger-outline btn-xs" data-arch-sc="${s.id}">Archivovat</button>`
                                           : `<span class="tiny muted">—</span>`
                                       }
                                     </td>
                                   </tr>`
                                 )
                                 .join("")}
                             </tbody>
                           </table>`
                    }
                  </div>
                </section>
              `;
            })
            .join("")
    }
  `;

  const toggleArch = container.querySelector("#toggle-archived");
  if (toggleArch) {
    toggleArch.addEventListener("change", () => {
      catalogState.includeArchived = toggleArch.checked;
      renderCatalog(container, ctx);
    });
  }

  const newGrpBtn = container.querySelector("#btn-new-group");
  if (newGrpBtn) {
    newGrpBtn.addEventListener("click", () => openGroupModal(null, testers, reload));
  }

  container.querySelectorAll("[data-edit-grp]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const grp = groups.find((x) => x.id === Number(btn.dataset.editGrp));
      if (grp) openGroupModal(grp, testers, reload);
    });
  });

  container.querySelectorAll("[data-arch-grp]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const grp = groups.find((x) => x.id === Number(btn.dataset.archGrp));
      if (!grp) return;
      openModal({
        title: `Archivovat skupinu „${grp.name}“?`,
        bodyHtml: `<p class="small">Skupina a všechny její scénáře zmizí z aktivní nabídky. Výsledky v již provedených a uzavřených verzích zůstanou zachovány. Neprovedené scénáře v otevřených verzích budou odebrány.</p>`,
        footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-danger" id="confirm-arch-grp">Archivovat skupinu</button>`,
        onMount(root, close) {
          root.querySelector("#confirm-arch-grp").addEventListener("click", async () => {
            try {
              await api.del(`/api/groups/${grp.id}`);
              toast("Skupina byla archivována.", "ok");
              close();
              await reload();
            } catch (err) {
              toast(err.message, "err");
            }
          });
        },
      });
    });
  });

  container.querySelectorAll("[data-add-sc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const grp = groups.find((x) => x.id === Number(btn.dataset.addSc));
      if (grp) openScenarioModal(grp, null, reload);
    });
  });

  container.querySelectorAll("[data-edit-sc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [gid, sid] = btn.dataset.editSc.split(":").map(Number);
      const grp = groups.find((x) => x.id === gid);
      const sc = grp ? grp.scenarios.find((s) => s.id === sid) : null;
      if (grp && sc) openScenarioModal(grp, sc, reload);
    });
  });

  container.querySelectorAll("[data-arch-sc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sid = Number(btn.dataset.archSc);
      openModal({
        title: "Archivovat scénář?",
        bodyHtml: `<p class="small">Scénář zmizí z nabídky a nových verzí. Výsledky dřívějších verzí (i již otestované výsledky v běžící verzi) zůstanou plně zachovány.</p>`,
        footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-danger" id="confirm-arch-sc">Archivovat scénář</button>`,
        onMount(root, close) {
          root.querySelector("#confirm-arch-sc").addEventListener("click", async () => {
            try {
              await api.del(`/api/scenarios/${sid}`);
              toast("Scénář byl archivován.", "ok");
              close();
              await reload();
            } catch (err) {
              toast(err.message, "err");
            }
          });
        },
      });
    });
  });
}
