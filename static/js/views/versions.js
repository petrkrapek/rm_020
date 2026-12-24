import { api } from "../api.js";
import {
  errorNotice,
  esc,
  facts,
  keepFocus,
  notice,
  openModal,
  plural,
  statusLabel,
  tag,
  tallyList,
  toast,
  todayIsoDate,
  userOptionsHtml,
  versionName,
  versionStatusTag,
} from "../ui.js";

const scenarioCount = (n) => plural(n, "scénář", "scénáře", "scénářů");
const reportUrl = (v) => `/api/versions/${v.kind === "incremental" && v.parent_version_id ? v.parent_version_id : v.id}/report.pdf`;

function openCreateMainModal(onCreated) {
  openModal({
    title: "Založit hlavní verzi",
    bodyHtml: `
      <p>Do verze se zařadí všechny aktivní scénáře. Na otestování budou 2 dny od založení.</p>
      <div id="vm-err"></div>
      <form id="vm-form" class="stack" novalidate>
        <div class="field">
          <label for="vm-num">Číslo verze</label>
          <input id="vm-num" class="input input-short" inputmode="numeric" maxlength="3" placeholder="např. 680" autocomplete="off" aria-describedby="vm-num-hint" />
          <div class="field-hint" id="vm-num-hint">Tři číslice podle označení dodavatele.</div>
        </div>
        <div class="field">
          <label for="vm-note">Co verze přináší (nepovinné)</label>
          <textarea id="vm-note" class="textarea"></textarea>
        </div>
      </form>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="submit" form="vm-form" class="btn btn-primary">Založit hlavní verzi</button>`,
    onMount(root, close) {
      root.querySelector("#vm-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = root.querySelector("#vm-err");
        errBox.innerHTML = "";
        const version_number = root.querySelector("#vm-num").value.trim();
        const note = root.querySelector("#vm-note").value.trim();
        try {
          const res = await api.post("/api/versions", { version_number, kind: "main", note });
          toast(`Hlavní verze ${res.version.version_number} je založená, obsahuje ${scenarioCount(res.version.scenario_count)}.`, "ok");
          close();
          await onCreated();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
        }
      });
    },
  });
}

function openCreateIncrementalModal(openMains, onCreated) {
  openModal({
    title: "Založit přírůstkovou verzi",
    large: true,
    bodyHtml: `
      <p class="measure">Přírůstková verze opravuje chyby hlavní verze. Vyberte scénáře, které je potřeba otestovat znovu. Scénáře s blokrem jsou už vybrané.</p>
      <div id="vi-err"></div>
      <form id="vi-form" class="stack" novalidate>
        <div class="form-grid">
          <div class="field">
            <label for="vi-num">Číslo přírůstkové verze</label>
            <input id="vi-num" class="input input-short" inputmode="numeric" maxlength="3" placeholder="např. 681" autocomplete="off" aria-describedby="vi-num-hint" />
            <div class="field-hint" id="vi-num-hint">Tři číslice podle označení dodavatele.</div>
          </div>
          <div class="field">
            <label for="vi-parent">Opravuje hlavní verzi</label>
            <select id="vi-parent" class="select">
              ${openMains.map((m) => `<option value="${m.id}">${esc(m.version_number)} (${plural(m.counts.blockers, "blokr", "blokry", "blokrů")})</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="field">
          <label for="vi-note">Co oprava řeší (nepovinné)</label>
          <textarea id="vi-note" class="textarea"></textarea>
        </div>
        <div class="stack-s">
          <div class="row row-between">
            <span class="field-label">Scénáře k otestování</span>
            <span class="soft" id="vi-sel-count" aria-live="polite"></span>
          </div>
          <div id="vi-prefill-box" class="scroll-list"></div>
        </div>
      </form>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="submit" form="vi-form" class="btn btn-primary">Založit přírůstkovou verzi</button>`,
    onMount(root, close) {
      const parentSel = root.querySelector("#vi-parent");
      const box = root.querySelector("#vi-prefill-box");
      const countLbl = root.querySelector("#vi-sel-count");

      const updateCount = () => {
        const n = root.querySelectorAll("input[name='vi-sid']:checked").length;
        countLbl.textContent = n === 0 ? "Není vybraný žádný scénář" : `Vybráno: ${scenarioCount(n)}`;
      };

      const loadPrefill = async () => {
        box.innerHTML = `<p class="soft">Načítám scénáře…</p>`;
        try {
          const data = await api.get(`/api/versions/${parentSel.value}/incremental-prefill`);
          box.innerHTML = data.groups
            .map(
              (g) => `
              <div class="scope">
                <div class="scope-head">
                  <strong>${esc(g.name)}</strong>
                  <div class="row">
                    <button type="button" class="btn btn-quiet btn-s" data-grp-all="${g.id}" aria-label="Vybrat vše ve skupině ${esc(g.name)}">Vybrat vše</button>
                    <button type="button" class="btn btn-quiet btn-s" data-grp-none="${g.id}" aria-label="Zrušit výběr ve skupině ${esc(g.name)}">Zrušit výběr</button>
                  </div>
                </div>
                <div class="scope-body">
                  ${g.scenarios
                    .map(
                      (s) => `
                      <div class="scope-row">
                        <label class="check">
                          <input type="checkbox" name="vi-sid" data-grp-id="${g.id}" value="${s.id}" ${s.preselected ? "checked" : ""} />
                          <span>${esc(s.title)}</span>
                        </label>
                        <div class="row">
                          ${s.in_open_incrementals.length ? tag(`Už je ve verzi ${s.in_open_incrementals.join(", ")}`) : ""}
                          ${s.main_status ? statusLabel(s.main_status, s.main_status_label, s.main_is_blocker) : ""}
                        </div>
                      </div>`
                    )
                    .join("")}
                </div>
              </div>`
            )
            .join("");

          const setGroup = (gid, checked) => {
            box.querySelectorAll(`input[data-grp-id='${gid}']`).forEach((c) => (c.checked = checked));
            updateCount();
          };
          box.querySelectorAll("input[name='vi-sid']").forEach((c) => c.addEventListener("change", updateCount));
          box.querySelectorAll("[data-grp-all]").forEach((b) => b.addEventListener("click", () => setGroup(b.dataset.grpAll, true)));
          box.querySelectorAll("[data-grp-none]").forEach((b) => b.addEventListener("click", () => setGroup(b.dataset.grpNone, false)));
          updateCount();
        } catch (err) {
          box.innerHTML = errorNotice(err.message);
        }
      };

      parentSel.addEventListener("change", loadPrefill);
      loadPrefill();

      root.querySelector("#vi-form").addEventListener("submit", async (e) => {
        e.preventDefault();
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
          toast(`Přírůstková verze ${res.version.version_number} je založená.`, "ok");
          close();
          await onCreated();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
          errBox.scrollIntoView({ block: "nearest" });
        }
      });
    },
  });
}

function openDeployModal(v, onSaved) {
  const c = v.counts;
  const open = [];
  if (c.blockers > 0) open.push(plural(c.blockers, "blokr", "blokry", "blokrů"));
  if (c.pending > 0) open.push(plural(c.pending, "nedokončený test", "nedokončené testy", "nedokončených testů"));
  const conflictNote = c.conflicts > 0 ? `, z toho ${plural(c.conflicts, "rozpor", "rozpory", "rozporů")}` : "";

  openModal({
    title: `Označit verzi ${v.version_number} jako nasazenou?`,
    bodyHtml: `
      ${
        open.length
          ? notice("wait", `<div><strong>Ve verzi zbývá ${esc(open.join(" a ") + conflictNote)}.</strong> <div>Pokud náměstek pro IT nasazení přesto schválil, můžete pokračovat.</div></div>`)
          : ""
      }
      <p>Verze se trvale uzamkne${v.kind === "main" ? " i se svými otevřenými přírůstkovými verzemi" : ""} a výsledky testů už nepůjde změnit.</p>
      <div id="dep-err"></div>
      <form id="dep-form" class="form-grid" novalidate>
        <div class="field">
          <label for="dep-by">Kdo nasazení schválil</label>
          <input id="dep-by" class="input" placeholder="např. Ing. Petr Novotný" autocomplete="off" />
        </div>
        <div class="field">
          <label for="dep-date">Datum schválení</label>
          <input id="dep-date" class="input" type="date" value="${todayIsoDate()}" />
        </div>
      </form>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="submit" form="dep-form" class="btn btn-primary">Označit jako nasazenou</button>`,
    onMount(root, close) {
      root.querySelector("#dep-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = root.querySelector("#dep-err");
        errBox.innerHTML = "";
        try {
          const res = await api.post(`/api/versions/${v.id}/status`, {
            status: "deployed",
            approved_by: root.querySelector("#dep-by").value.trim(),
            approved_at: root.querySelector("#dep-date").value,
          });
          const locked = res.auto_locked_incrementals || [];
          toast(
            `Verze ${v.version_number} je označená jako nasazená a uzamčená.${locked.length ? ` Uzamkly se i přírůstkové verze: ${locked.join(", ")}.` : ""}`,
            "ok"
          );
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
        }
      });
    },
  });
}

function openCloseStatusModal(v, targetStatus, onSaved) {
  const copy =
    targetStatus === "rejected"
      ? { title: `Zamítnout verzi ${v.version_number}?`, action: "Zamítnout verzi", done: `Verze ${v.version_number} je zamítnutá.` }
      : { title: `Stáhnout verzi ${v.version_number} z testování?`, action: "Stáhnout z testování", done: `Verze ${v.version_number} je stažená z testování.` };
  openModal({
    title: copy.title,
    bodyHtml: `<p>Verze se trvale uzamkne a výsledky testů už nepůjde změnit. Dosavadní výsledky zůstanou uložené.${v.kind === "main" ? " Spolu s ní se uzavřou i její otevřené přírůstkové verze." : ""}</p><div id="cl-err"></div>`,
    footerHtml: `<button type="button" class="btn" data-close="1">Ponechat otevřenou</button><button type="button" class="btn btn-bad" id="cl-save">${copy.action}</button>`,
    onMount(root, close) {
      root.querySelector("#cl-save").addEventListener("click", async () => {
        try {
          const res = await api.post(`/api/versions/${v.id}/status`, { status: targetStatus });
          const locked = res.auto_locked_incrementals || [];
          toast(`${copy.done}${locked.length ? ` Uzavřely se i přírůstkové verze: ${locked.join(", ")}.` : ""}`, "ok");
          close();
          await onSaved();
        } catch (err) {
          root.querySelector("#cl-err").innerHTML = errorNotice(err.message);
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
    title: `Kdo testuje verzi ${v.version_number}`,
    large: true,
    bodyHtml: `
      <div class="measure stack-s soft">
        <p>Při dvojí slepé kontrole test nezávisle potvrdí hlavní tester i zástup. Výsledek prvního je skrytý, dokud neuloží svůj i druhý.</p>
        <p>Delegát v této verzi zastoupí hlavního testera nebo zástup. Nastavíte ho pro celou skupinu, nebo jen pro jeden scénář.</p>
      </div>
      <div class="scroll-list">
        ${groups
          .map((g) => {
            const gItems = data.items.filter((it) => it.group_id === g.id);
            return `
              <section class="scope">
                <div class="scope-head">
                  <strong>${esc(g.name)}</strong>
                  <span class="soft">${scenarioCount(gItems.length)}</span>
                </div>
                <div class="scope-body">
                  <div class="delegate-row">
                    <label class="check">
                      <input type="checkbox" id="vgs-dc-${g.id}" ${g.double_check_enabled ? "checked" : ""} />
                      <span><strong>Celá skupina:</strong> dvojí kontrola</span>
                    </label>
                    <div class="field">
                      <label for="vgs-s1-${g.id}">Místo hlavního testera</label>
                      <select class="select" id="vgs-s1-${g.id}">${userOptionsHtml(users, g.slot1_delegate_user_id, "Bez delegáta")}</select>
                    </div>
                    <div class="field">
                      <label for="vgs-s2-${g.id}">Místo zástupu</label>
                      <select class="select" id="vgs-s2-${g.id}">${userOptionsHtml(users, g.slot2_delegate_user_id, "Bez delegáta")}</select>
                    </div>
                    <button type="button" class="btn" data-save-vgs="${g.id}" aria-label="Uložit pro celou skupinu ${esc(g.name)}">Uložit</button>
                  </div>
                  ${gItems
                    .map(
                      (it) => `
                      <div class="delegate-row">
                        <div>
                          <div>${esc(it.scenario_title)}</div>
                          <label class="check">
                            <input type="checkbox" id="vs-dc-${it.id}" ${it.double_check_enabled ? "checked" : ""} ${it.double_check_enabled && it.completed_slots > 0 ? "disabled" : ""} />
                            <span class="soft">Dvojí kontrola${it.completed_slots ? `, hotovo ${it.completed_slots} z ${it.required_slots}` : ""}${it.double_check_enabled && it.completed_slots > 0 ? ", nejde vypnout" : ""}</span>
                          </label>
                        </div>
                        <select class="select" id="vs-s1-${it.id}" aria-label="Místo hlavního testera, ${esc(it.scenario_title)}">${userOptionsHtml(users, it.slot1_delegate_own ? it.slot1_delegate_own.id : null, "Podle skupiny")}</select>
                        <select class="select" id="vs-s2-${it.id}" aria-label="Místo zástupu, ${esc(it.scenario_title)}">${userOptionsHtml(users, it.slot2_delegate_own ? it.slot2_delegate_own.id : null, "Podle skupiny")}</select>
                        <button type="button" class="btn" data-save-vs="${it.id}" aria-label="Uložit pro scénář ${esc(it.scenario_title)}">Uložit</button>
                      </div>`
                    )
                    .join("")}
                </div>
              </section>
            `;
          })
          .join("")}
      </div>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zavřít</button>`,
    onMount(root, close) {
      root.querySelectorAll("[data-save-vgs]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const gid = Number(btn.dataset.saveVgs);
          const s1 = root.querySelector(`#vgs-s1-${gid}`).value;
          const s2 = root.querySelector(`#vgs-s2-${gid}`).value;
          try {
            await api.put(`/api/versions/${versionId}/groups/${gid}/settings`, {
              double_check_enabled: root.querySelector(`#vgs-dc-${gid}`).checked,
              slot1_delegate_user_id: s1 ? Number(s1) : null,
              slot2_delegate_user_id: s2 ? Number(s2) : null,
            });
            toast("Přiřazení pro celou skupinu je uložené.", "ok");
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
          const s1 = root.querySelector(`#vs-s1-${vsId}`).value;
          const s2 = root.querySelector(`#vs-s2-${vsId}`).value;
          try {
            await api.put(`/api/version-scenarios/${vsId}/settings`, {
              double_check_enabled: root.querySelector(`#vs-dc-${vsId}`).checked,
              slot1_delegate_user_id: s1 ? Number(s1) : null,
              slot2_delegate_user_id: s2 ? Number(s2) : null,
            });
            toast("Přiřazení scénáře je uložené.", "ok");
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
    title: `Scénáře ve verzi ${v.version_number}`,
    large: true,
    bodyHtml: `
      <p>Vyberte scénáře, které se mají v této verzi otestovat. Už otestované scénáře odebrat nejde.</p>
      <div id="sc-scope-err"></div>
      <div class="scroll-list">
        ${data.groups
          .map(
            (g) => `
            <div class="scope">
              <div class="scope-head"><strong>${esc(g.name)}</strong></div>
              <div class="scope-body">
                ${g.scenarios
                  .map(
                    (s) => `
                    <div class="scope-row">
                      <label class="check">
                        <input type="checkbox" name="ed-sid" value="${s.id}" ${s.selected ? "checked" : ""} ${s.has_executions ? "disabled" : ""} />
                        <span>${esc(s.title)}</span>
                      </label>
                      ${s.has_executions ? `<span class="soft">Už otestováno</span>` : ""}
                    </div>`
                  )
                  .join("")}
              </div>
            </div>`
          )
          .join("")}
      </div>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="button" class="btn btn-primary" id="save-scope">Uložit scénáře</button>`,
    onMount(root, close) {
      root.querySelector("#save-scope").addEventListener("click", async () => {
        const ids = Array.from(root.querySelectorAll("input[name='ed-sid']:checked")).map((c) => Number(c.value));
        try {
          await api.put(`/api/versions/${versionId}/scope`, { scenario_ids: ids });
          toast(`Scénáře ve verzi ${v.version_number} jsou uložené.`, "ok");
          close();
          await onSaved();
        } catch (err) {
          const box = root.querySelector("#sc-scope-err");
          box.innerHTML = errorNotice(err.message);
          box.scrollIntoView({ block: "nearest" });
        }
      });
    },
  });
}

function openVersionHtml(v) {
  return `
    <article class="version" aria-labelledby="version-${v.id}">
      <div class="row row-between">
        <div class="row">
          <h3 class="test-title" id="version-${v.id}">${esc(versionName(v.kind, v.version_number))}</h3>
          ${v.is_past_due ? tag("Po termínu", "wait") : ""}
        </div>
        <div class="row">
          <button type="button" class="btn btn-quiet btn-s" data-dc-settings="${v.id}">Kdo testuje</button>
          ${v.kind === "incremental" ? `<button type="button" class="btn btn-quiet btn-s" data-edit-scope="${v.id}">Upravit scénáře</button>` : ""}
          <a class="btn btn-quiet btn-s" href="${reportUrl(v)}">Stáhnout PDF report</a>
        </div>
      </div>
      ${v.note ? `<p class="soft measure">${esc(v.note)}</p>` : ""}
      ${facts([
        ["Založeno", v.created_at_cz],
        ["Termín testování", v.due_at_cz],
        ["Opravuje hlavní verzi", v.parent_version_number],
        ["Rozsah", `${scenarioCount(v.counts.total)} v ${plural(v.group_count, "skupině", "skupinách", "skupinách")}`],
      ])}
      ${tallyList(v.counts)}
      <div class="row">
        <button type="button" class="btn" data-deploy="${v.id}">Označit jako nasazenou</button>
        <button type="button" class="btn" data-withdraw="${v.id}">Stáhnout z testování</button>
        <button type="button" class="btn btn-bad-outline" data-reject="${v.id}">Zamítnout</button>
      </div>
    </article>`;
}

function closedVersionHtml(v) {
  return `
    <tr>
      <td><strong>${esc(versionName(v.kind, v.version_number))}</strong>${v.parent_version_number ? `<div class="small soft">Opravuje ${esc(v.parent_version_number)}</div>` : ""}</td>
      <td>${versionStatusTag(v.status, v.status_label)}</td>
      <td data-label="Založeno a uzamčeno">${esc(v.created_at_cz)}<div class="small soft">${v.locked_at_cz ? `Uzamčeno ${esc(v.locked_at_cz)}` : ""}</div></td>
      <td data-label="Schválil(a)">${v.approved_by ? `${esc(v.approved_by)}<div class="small soft">${esc(v.approved_at_cz || v.approved_at)}</div>` : ""}</td>
      <td data-label="Výsledky">${tallyList(v.counts, { compact: true })}</td>
      <td class="actions"><a class="btn btn-quiet btn-s" href="${reportUrl(v)}" aria-label="Stáhnout PDF report verze ${esc(v.version_number)}">Stáhnout PDF</a></td>
    </tr>`;
}

export async function renderVersions(container, ctx) {
  const [vRes, dirRes] = await Promise.all([api.get("/api/versions"), api.get("/api/users/directory")]);
  const versions = vRes.versions || [];
  const users = dirRes.users || [];
  const openVersions = versions.filter((v) => v.status === "open");
  const closedVersions = versions.filter((v) => v.status !== "open");
  const openMains = openVersions.filter((v) => v.kind === "main");

  const reload = () =>
    keepFocus(container, async () => {
      await ctx.refreshBadges();
      await renderVersions(container, ctx);
    });

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Správa verzí</h1>
        <p class="measure">Přírůstkovou verzi jde založit jen k otevřené hlavní verzi.</p>
      </div>
      <div class="row">
        <button type="button" class="btn" id="btn-new-inc" ${openMains.length === 0 ? "disabled" : ""}>Založit přírůstkovou verzi</button>
        <button type="button" class="btn btn-primary" id="btn-new-main">Založit hlavní verzi</button>
      </div>
    </div>

    <section class="stack-s">
      <h2>Otevřené verze</h2>
      <div class="sheet">
        ${
          openVersions.length === 0
            ? `<div class="empty"><h3>Žádná verze není otevřená</h3><p class="soft">Až dodavatel předá novou verzi NIS Chameleon, založte ji tlačítkem Založit hlavní verzi.</p></div>`
            : openVersions.map(openVersionHtml).join("")
        }
      </div>
    </section>

    <section class="stack-s">
      <h2>Uzavřené verze</h2>
      <div class="sheet">
        ${
          closedVersions.length === 0
            ? `<div class="empty"><p class="soft">Tady najdete verze, které jste nasadili, zamítli nebo stáhli z testování.</p></div>`
            : `<div class="table-wrap"><table class="table">
                 <thead><tr><th>Verze</th><th>Stav</th><th>Založeno</th><th>Schválil(a)</th><th>Výsledky</th><th><span class="visually-hidden">Report</span></th></tr></thead>
                 <tbody>${closedVersions.map(closedVersionHtml).join("")}</tbody>
               </table></div>`
        }
      </div>
    </section>
  `;

  const byId = (id) => versions.find((x) => x.id === Number(id));
  const onEach = (attr, handler) =>
    container.querySelectorAll(`[data-${attr}]`).forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          await handler(b.getAttribute(`data-${attr}`));
        } catch (err) {
          toast(err.message, "err");
        }
      })
    );

  container.querySelector("#btn-new-main").addEventListener("click", () => openCreateMainModal(reload));
  container.querySelector("#btn-new-inc").addEventListener("click", () => openCreateIncrementalModal(openMains, reload));
  onEach("dc-settings", (id) => openSettingsModal(Number(id), users, reload));
  onEach("edit-scope", (id) => openEditScopeModal(Number(id), reload));
  onEach("deploy", (id) => openDeployModal(byId(id), reload));
  onEach("reject", (id) => openCloseStatusModal(byId(id), "rejected", reload));
  onEach("withdraw", (id) => openCloseStatusModal(byId(id), "withdrawn", reload));
}
