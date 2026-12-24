import { api } from "../api.js";
import { esc, generatePassword, openModal, roleBadgesHtml, toast } from "../ui.js";

function openCreateUserModal(onSaved) {
  openModal({
    title: "Nový lokální uživatelský účet",
    bodyHtml: `
      <div id="usr-err"></div>
      <div class="form-grid">
        <div class="field">
          <label for="u-login">Uživatelské jméno *</label>
          <input id="u-login" class="input" required placeholder="např. novak" autocomplete="off" />
        </div>
        <div class="field">
          <label for="u-name">Celé jméno *</label>
          <input id="u-name" class="input" required placeholder="např. Bc. Jan Novák" />
        </div>
      </div>
      <div class="field">
        <label for="u-pw">Heslo (nejméně 12 znaků) *</label>
        <div style="display:flex; gap:6px;">
          <input id="u-pw" class="input mono" type="text" required minlength="12" placeholder="Min. 12 znaků" autocomplete="new-password" />
          <button type="button" class="btn btn-sm" id="u-gen-pw">Vygenerovat</button>
        </div>
        <div class="form-hint" id="u-pw-hint">Minimálně 12 znaků.</div>
      </div>
      <div class="field">
        <span class="field-label">Role (lze kombinovat) *</span>
        <div style="display:flex; flex-direction:column; gap:7px; padding:10px; border:1px solid var(--border); border-radius:var(--radius-sm); background:var(--surface-alt);">
          <label class="checkbox-row"><input type="checkbox" id="u-r-admin" /> <span><strong>Administrátor</strong> — správa verzí, uživatelů, matice, blokrů a exportu</span></label>
          <label class="checkbox-row"><input type="checkbox" id="u-r-tester" checked /> <span><strong>Tester</strong> — testování scénářů svých skupin</span></label>
          <label class="checkbox-row"><input type="checkbox" id="u-r-sup" /> <span><strong>Dohled</strong> — náhled na dashboard a export PDF reportu</span></label>
        </div>
      </div>
      <div style="display:flex; flex-direction:column; gap:7px;">
        <label class="checkbox-row"><input type="checkbox" id="u-can-edit" /> Povolit změnu již potvrzeného výsledku testu (ukládá se do historie)</label>
        <label class="checkbox-row"><input type="checkbox" id="u-must-chg" /> Vyžadovat změnu hesla po prvním přihlášení</label>
      </div>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-primary" id="u-save">Vytvořit účet</button>`,
    onMount(root, close) {
      const pwInp = root.querySelector("#u-pw");
      const pwHint = root.querySelector("#u-pw-hint");
      const syncHint = () => {
        const len = pwInp.value.length;
        pwHint.textContent = len >= 12 ? `Délka hesla: ${len} znaků (v pořádku).` : `Délka hesla: ${len}/12 znaků.`;
        pwHint.style.color = len >= 12 ? "var(--ok-fg)" : "var(--warn-fg)";
      };
      pwInp.addEventListener("input", syncHint);
      root.querySelector("#u-gen-pw").addEventListener("click", () => {
        pwInp.value = generatePassword(16);
        syncHint();
      });
      root.querySelector("#u-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#usr-err");
        errBox.innerHTML = "";
        try {
          await api.post("/api/users", {
            username: root.querySelector("#u-login").value.trim(),
            full_name: root.querySelector("#u-name").value.trim(),
            password: pwInp.value,
            is_admin: root.querySelector("#u-r-admin").checked,
            is_tester: root.querySelector("#u-r-tester").checked,
            is_supervisor: root.querySelector("#u-r-sup").checked,
            can_edit_confirmed_results: root.querySelector("#u-can-edit").checked,
            must_change_password: root.querySelector("#u-must-chg").checked,
          });
          toast("Uživatelský účet byl vytvořen.", "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

function openEditUserModal(u, currentUserId, onSaved) {
  const isSelf = u.id === currentUserId;
  openModal({
    title: `Upravit účet: ${u.username}`,
    bodyHtml: `
      <div id="ue-err"></div>
      <div class="field">
        <label for="ue-name">Celé jméno</label>
        <input id="ue-name" class="input" value="${esc(u.full_name)}" />
      </div>
      <div class="field">
        <span class="field-label">Role</span>
        <div style="display:flex; flex-direction:column; gap:7px; padding:10px; border:1px solid var(--border); border-radius:var(--radius-sm); background:var(--surface-alt);">
          <label class="checkbox-row"><input type="checkbox" id="ue-r-admin" ${u.is_admin ? "checked" : ""} ${isSelf ? "disabled" : ""} /> Administrátor</label>
          <label class="checkbox-row"><input type="checkbox" id="ue-r-tester" ${u.is_tester ? "checked" : ""} /> Tester</label>
          <label class="checkbox-row"><input type="checkbox" id="ue-r-sup" ${u.is_supervisor ? "checked" : ""} /> Dohled</label>
        </div>
      </div>
      <label class="checkbox-row"><input type="checkbox" id="ue-can-edit" ${u.can_edit_confirmed_results ? "checked" : ""} /> Povolit změnu potvrzeného výsledku testu</label>
      <label class="checkbox-row"><input type="checkbox" id="ue-active" ${u.is_active ? "checked" : ""} ${isSelf ? "disabled" : ""} /> Účet je aktivní</label>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-primary" id="ue-save">Uložit změny</button>`,
    onMount(root, close) {
      root.querySelector("#ue-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#ue-err");
        errBox.innerHTML = "";
        try {
          await api.patch(`/api/users/${u.id}`, {
            full_name: root.querySelector("#ue-name").value.trim(),
            is_admin: root.querySelector("#ue-r-admin").checked,
            is_tester: root.querySelector("#ue-r-tester").checked,
            is_supervisor: root.querySelector("#ue-r-sup").checked,
            can_edit_confirmed_results: root.querySelector("#ue-can-edit").checked,
            is_active: root.querySelector("#ue-active").checked,
          });
          toast("Účet byl aktualizován.", "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

function openResetPasswordModal(u, onSaved) {
  openModal({
    title: `Obnova hesla: ${u.full_name}`,
    bodyHtml: `
      <div class="banner banner-info small">Obnova hesla okamžitě ukončí všechna předchozí přihlášení tohoto uživatele.</div>
      <div id="rp-err"></div>
      <div class="field">
        <label for="rp-pw">Nové heslo (nejméně 12 znaků) *</label>
        <div style="display:flex; gap:6px;">
          <input id="rp-pw" class="input mono" type="text" required minlength="12" placeholder="Min. 12 znaků" autocomplete="new-password" />
          <button type="button" class="btn btn-sm" id="rp-gen">Vygenerovat</button>
        </div>
      </div>
      <label class="checkbox-row"><input type="checkbox" id="rp-must-chg" checked /> Vyžadovat změnu hesla po přihlášení</label>
    `,
    footerHtml: `<button class="btn" data-close="1">Zrušit</button><button class="btn btn-primary" id="rp-save">Nastavit nové heslo</button>`,
    onMount(root, close) {
      const inp = root.querySelector("#rp-pw");
      root.querySelector("#rp-gen").addEventListener("click", () => (inp.value = generatePassword(16)));
      root.querySelector("#rp-save").addEventListener("click", async () => {
        const errBox = root.querySelector("#rp-err");
        errBox.innerHTML = "";
        try {
          await api.post(`/api/users/${u.id}/reset-password`, {
            new_password: inp.value,
            must_change_password: root.querySelector("#rp-must-chg").checked,
          });
          toast(`Heslo uživatele ${u.username} bylo obnoveno.`, "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
        }
      });
    },
  });
}

export async function renderUsers(container, ctx) {
  const res = await api.get("/api/users");
  const users = res.users || [];

  const reload = () => renderUsers(container, ctx);

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Uživatelské účty</h1>
        <p class="page-header-sub">Lokální účty bez AD/SSO. Heslo má nejméně 12 znaků; obnovu hesla a správu rolí řeší výhradně administrátor.</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-primary" id="btn-new-user">+ Nový uživatel</button>
      </div>
    </div>

    <div class="card table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Jméno / Login</th>
            <th>Role a oprávnění</th>
            <th>Stav</th>
            <th class="right">Akce</th>
          </tr>
        </thead>
        <tbody>
          ${users
            .map(
              (u) => `
              <tr style="${u.is_active ? "" : "opacity:0.6;"}">
                <td>
                  <div style="font-weight:600; color:var(--navy);">${esc(u.full_name)}</div>
                  <div class="tiny muted">@${esc(u.username)}</div>
                </td>
                <td><div style="display:flex; flex-wrap:wrap; gap:4px;">${roleBadgesHtml(u)}</div></td>
                <td>${u.is_active ? `<span class="badge badge-passed">Aktivní</span>` : `<span class="badge badge-not_testable">Deaktivován</span>`}</td>
                <td class="right" style="white-space:nowrap;">
                  <button class="btn btn-ghost btn-xs" data-edit-user="${u.id}">Upravit</button>
                  <button class="btn btn-xs" data-reset-pw="${u.id}">Obnovit heslo</button>
                </td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;

  container.querySelector("#btn-new-user").addEventListener("click", () => openCreateUserModal(reload));
  container.querySelectorAll("[data-edit-user]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const u = users.find((x) => x.id === Number(btn.dataset.editUser));
      if (u) openEditUserModal(u, ctx.user.id, reload);
    })
  );
  container.querySelectorAll("[data-reset-pw]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const u = users.find((x) => x.id === Number(btn.dataset.resetPw));
      if (u) openResetPasswordModal(u, reload);
    })
  );
}
