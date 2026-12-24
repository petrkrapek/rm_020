import { api } from "../api.js";
import { errorNotice, esc, keepFocus, openModal, plural, tag, toast, userOptionsHtml } from "../ui.js";

const catalogState = {
  includeArchived: false,
};

function openGroupModal(existing, testers, onSaved) {
  const isEdit = Boolean(existing);
  const depIds = new Set(existing ? existing.deputies.map((d) => d.id) : []);

  openModal({
    title: isEdit ? "Upravit skupinu" : "Nová skupina",
    bodyHtml: `
      <div id="grp-err"></div>
      <form id="grp-form" class="stack" novalidate>
        <div class="field">
          <label for="grp-name">Název skupiny</label>
          <input id="grp-name" class="input" value="${esc(existing ? existing.name : "")}" placeholder="např. Příjem a evidence pacientů" autocomplete="off" />
        </div>
        <div class="field">
          <label for="grp-desc">Popis (nepovinný)</label>
          <textarea id="grp-desc" class="textarea">${esc(existing ? existing.description : "")}</textarea>
        </div>
        <div class="field">
          <label for="grp-lead">Hlavní tester</label>
          <select id="grp-lead" class="select">${userOptionsHtml(testers, existing && existing.lead_tester ? existing.lead_tester.id : null, "Zatím neurčen")}</select>
        </div>
        <div class="field">
          <span class="field-label">Zástup</span>
          ${
            testers.length === 0
              ? `<p class="soft">Žádný uživatel nemá roli tester. Přidáte ji v části Uživatelé.</p>`
              : `<div class="choice-box choice-box-2">${testers
                  .map(
                    (t) => `
                    <label class="check">
                      <input type="checkbox" name="grp-dep" value="${t.id}" ${depIds.has(t.id) ? "checked" : ""} />
                      <span>${esc(t.full_name)}</span>
                    </label>`
                  )
                  .join("")}</div>`
          }
          <div class="field-hint">Zástup může testovat kdykoli. Hlavní tester nemůže být zároveň zástupem téže skupiny.</div>
        </div>
        <div class="field">
          <label for="grp-order">Pořadí v seznamu</label>
          <input id="grp-order" class="input input-short" type="number" value="${existing ? existing.sort_order : 10}" />
          <div class="field-hint">Skupiny s nižším číslem jsou výš.</div>
        </div>
      </form>
    `,
    footerHtml: `
      <button type="button" class="btn" data-close="1">Zrušit</button>
      <button type="submit" form="grp-form" class="btn btn-primary">${isEdit ? "Uložit skupinu" : "Založit skupinu"}</button>
    `,
    onMount(root, close) {
      root.querySelector("#grp-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = root.querySelector("#grp-err");
        errBox.innerHTML = "";
        const name = root.querySelector("#grp-name").value.trim();
        const description = root.querySelector("#grp-desc").value.trim();
        const leadVal = root.querySelector("#grp-lead").value;
        const sortOrder = Number(root.querySelector("#grp-order").value) || 0;
        const deputyIds = Array.from(root.querySelectorAll("input[name='grp-dep']:checked")).map((c) => Number(c.value));
        if (!name) {
          errBox.innerHTML = errorNotice("Vyplňte název skupiny.");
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
            toast("Skupina je uložená.", "ok");
          } else {
            await api.post("/api/groups", {
              name,
              description,
              lead_tester_id: leadVal ? Number(leadVal) : null,
              deputy_ids: deputyIds,
              sort_order: sortOrder,
            });
            toast("Skupina je založená.", "ok");
          }
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
        }
      });
    },
  });
}

function openScenarioModal(group, existing, onSaved) {
  const isEdit = Boolean(existing);
  openModal({
    title: isEdit ? "Upravit scénář" : "Nový scénář",
    bodyHtml: `
      <p>${isEdit ? "Změna se projeví ve všech verzích, i v těch uzavřených a v jejich PDF reportech." : `Scénář se přidá do skupiny ${esc(group.name)} a hned se zařadí do otevřených hlavních verzí.`}</p>
      <div id="sc-err"></div>
      <form id="sc-form" class="stack" novalidate>
        <div class="field">
          <label for="sc-title">Název scénáře</label>
          <input id="sc-title" class="input" value="${esc(existing ? existing.title : "")}" placeholder="např. Založení nové hospitalizace" autocomplete="off" />
        </div>
        <div class="field">
          <label for="sc-desc">Co scénář ověřuje (nepovinné)</label>
          <textarea id="sc-desc" class="textarea">${esc(existing ? existing.description : "")}</textarea>
        </div>
        <div class="field">
          <label for="sc-steps">Postup</label>
          <textarea id="sc-steps" class="textarea textarea-l" placeholder="1. Otevřete modul Příjem.&#10;2. Vyhledejte testovacího pacienta.">${esc(existing ? existing.steps : "")}</textarea>
          <div class="field-hint">Každý krok na nový řádek, ať podle něj může testovat i zástup.</div>
        </div>
        <div class="field">
          <label for="sc-exp">Očekávaný výsledek</label>
          <textarea id="sc-exp" class="textarea">${esc(existing ? existing.expected_result : "")}</textarea>
          <div class="field-hint">Podle čeho tester pozná, že test uspěl.</div>
        </div>
        <div class="field">
          <label for="sc-order">Pořadí ve skupině</label>
          <input id="sc-order" class="input input-short" type="number" value="${existing ? existing.sort_order : (group.scenarios.length + 1) * 10}" />
          <div class="field-hint">Scénáře s nižším číslem jsou výš.</div>
        </div>
      </form>
    `,
    footerHtml: `
      <button type="button" class="btn" data-close="1">Zrušit</button>
      <button type="submit" form="sc-form" class="btn btn-primary">${isEdit ? "Uložit scénář" : "Přidat scénář"}</button>
    `,
    onMount(root, close) {
      root.querySelector("#sc-form").addEventListener("submit", async (e) => {
        e.preventDefault();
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
          errBox.innerHTML = errorNotice("Vyplňte název scénáře.");
          return;
        }
        try {
          if (isEdit) {
            await api.patch(`/api/scenarios/${existing.id}`, payload);
            toast("Scénář je uložený.", "ok");
          } else {
            const res = await api.post(`/api/groups/${group.id}/scenarios`, payload);
            const cnt = (res.added_to_open_main_versions || []).length;
            toast(
              cnt > 0
                ? `Scénář je přidaný a zařazený do ${plural(cnt, "otevřené hlavní verze", "otevřených hlavních verzí", "otevřených hlavních verzí")}.`
                : "Scénář je přidaný.",
              "ok"
            );
          }
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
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

  const reload = () =>
    keepFocus(container, async () => {
      await ctx.refreshBadges();
      await renderCatalog(container, ctx);
    });

  const scenarioHtml = (g, s) => `
    <tr class="${s.is_archived ? "is-archived" : ""}">
      <td>
        <strong>${esc(s.title)}</strong> ${s.is_archived ? tag("Archivovaný") : ""}
        ${s.description ? `<div class="soft">${esc(s.description)}</div>` : ""}
      </td>
      <td class="pre" data-label="Postup">${esc(s.steps)}</td>
      <td class="pre" data-label="Očekávaný výsledek">${esc(s.expected_result)}</td>
      ${
        isAdmin
          ? `<td class="actions">${
              s.is_archived
                ? ""
                : `<button type="button" class="btn btn-quiet btn-s" data-edit-sc="${g.id}:${s.id}" aria-label="Upravit scénář ${esc(s.title)}">Upravit</button>
                   <button type="button" class="btn btn-quiet btn-s" data-arch-sc="${s.id}" aria-label="Archivovat scénář ${esc(s.title)}">Archivovat</button>`
            }</td>`
          : ""
      }
    </tr>`;

  const groupHtml = (g) => {
    const active = g.scenarios.filter((s) => !s.is_archived).length;
    const lead = g.lead_tester ? `Testuje ${g.lead_tester.full_name}` : "Hlavní tester není určen";
    const deputies = g.deputies.length ? `, zastupuje ${g.deputies.map((u) => u.full_name).join(", ")}` : "";
    return `
      <section class="sheet ${g.is_archived ? "is-archived" : ""}">
        <div class="sheet-head">
          <div>
            <div class="row"><h2>${esc(g.name)}</h2>${g.is_archived ? tag("Archivovaná") : ""}</div>
            ${g.description ? `<p class="soft">${esc(g.description)}</p>` : ""}
            <p>${esc(lead + deputies)}. ${plural(active, "scénář", "scénáře", "scénářů")}.</p>
          </div>
          <div class="row">
            ${isAdmin && !g.is_archived ? `<button type="button" class="btn btn-quiet btn-s" data-arch-grp="${g.id}">Archivovat skupinu</button><button type="button" class="btn btn-s" data-edit-grp="${g.id}">Upravit skupinu</button>` : ""}
            ${g.can_add_scenario ? `<button type="button" class="btn btn-s" data-add-sc="${g.id}">Přidat scénář</button>` : ""}
          </div>
        </div>
        ${
          g.scenarios.length === 0
            ? `<p class="sheet-pad soft">Skupina zatím nemá žádný scénář.</p>`
            : `<div class="table-wrap"><table class="table table-catalog">
                 <thead><tr><th>Scénář</th><th>Postup</th><th>Očekávaný výsledek</th>${isAdmin ? `<th><span class="visually-hidden">Akce</span></th>` : ""}</tr></thead>
                 <tbody>${g.scenarios.map((s) => scenarioHtml(g, s)).join("")}</tbody>
               </table></div>`
        }
      </section>`;
  };

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Skupiny a scénáře</h1>
        <p class="measure">${isAdmin ? "Co se u každé verze testuje a kdo za to odpovídá." : "Do skupin, kde jste hlavní tester nebo zástup, můžete přidávat scénáře. Upravuje a archivuje je administrátor."}</p>
      </div>
      ${
        isAdmin
          ? `<div class="row">
               <label class="check"><input type="checkbox" id="toggle-archived" ${catalogState.includeArchived ? "checked" : ""} /> <span>Zobrazit archivované</span></label>
               <button type="button" class="btn btn-primary" id="btn-new-group">Založit skupinu</button>
             </div>`
          : ""
      }
    </div>
    ${
      groups.length === 0
        ? `<div class="sheet empty"><h2>Zatím tu není žádná skupina</h2><p class="soft measure">${isAdmin ? "Založte skupinu pro oblast, kterou chcete testovat, například Příjem pacientů. Pak do ní přidejte scénáře." : "Skupiny zakládá administrátor."}</p></div>`
        : groups.map(groupHtml).join("")
    }
  `;

  const toggleArch = container.querySelector("#toggle-archived");
  if (toggleArch) {
    toggleArch.addEventListener("change", () => {
      catalogState.includeArchived = toggleArch.checked;
      keepFocus(container, () => renderCatalog(container, ctx));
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
        bodyHtml: `<p>Skupina i její scénáře zmizí z nabídky a z nových verzí. Neprovedené testy se odeberou z otevřených verzí. Dosavadní výsledky zůstanou uložené.</p>`,
        footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="button" class="btn btn-bad" id="confirm-arch-grp">Archivovat skupinu</button>`,
        onMount(root, close) {
          root.querySelector("#confirm-arch-grp").addEventListener("click", async () => {
            try {
              await api.del(`/api/groups/${grp.id}`);
              toast("Skupina je archivovaná.", "ok");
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
      const sc = groups.flatMap((g) => g.scenarios).find((x) => x.id === sid);
      openModal({
        title: `Archivovat scénář „${sc.title}“?`,
        bodyHtml: `<p>Scénář zmizí z nabídky a z nových verzí. Jeho neprovedené testy se odeberou z otevřených verzí. Dosavadní výsledky zůstanou uložené.</p>`,
        footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="button" class="btn btn-bad" id="confirm-arch-sc">Archivovat scénář</button>`,
        onMount(root, close) {
          root.querySelector("#confirm-arch-sc").addEventListener("click", async () => {
            try {
              await api.del(`/api/scenarios/${sid}`);
              toast("Scénář je archivovaný.", "ok");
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
