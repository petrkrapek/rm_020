import { api } from "../api.js";
import { bindPasswordHint, errorNotice, esc, generatePassword, keepFocus, openModal, roleTags, tag, toast } from "../ui.js";

function rolesFieldset(prefix, u = { is_tester: true }, isSelf = false) {
  return `
    <div class="field">
      <span class="field-label">Role</span>
      <div class="choice-box">
        <label class="check"><input type="checkbox" id="${prefix}-r-admin" ${u.is_admin ? "checked" : ""} ${isSelf ? "disabled" : ""} /> <span><strong>Administrátor</strong> spravuje verze, scénáře, testery a uživatele</span></label>
        <label class="check"><input type="checkbox" id="${prefix}-r-tester" ${u.is_tester ? "checked" : ""} /> <span><strong>Tester</strong> testuje scénáře svých skupin</span></label>
        <label class="check"><input type="checkbox" id="${prefix}-r-sup" ${u.is_supervisor ? "checked" : ""} /> <span><strong>Dohled</strong> vidí přehled verze a stahuje PDF report</span></label>
      </div>
      ${isSelf ? `<div class="field-hint">Vlastní účet nemůžete zbavit role administrátor ani deaktivovat.</div>` : ""}
    </div>
    <label class="check"><input type="checkbox" id="${prefix}-can-edit" ${u.can_edit_confirmed_results ? "checked" : ""} /> <span>Smí měnit už uložené výsledky testů (změny zůstávají v historii)</span></label>
  `;
}

function passwordField(id) {
  return `
    <div class="field">
      <label for="${id}">Heslo</label>
      <div class="input-group">
        <input id="${id}" class="input mono" type="text" required autocomplete="new-password" spellcheck="false" aria-describedby="${id}-hint" />
        <button type="button" class="btn" id="${id}-gen">Vygenerovat</button>
      </div>
      <div class="field-hint" id="${id}-hint"></div>
    </div>
  `;
}

function bindPasswordField(root, id) {
  const input = root.querySelector(`#${id}`);
  const sync = bindPasswordHint(input, root.querySelector(`#${id}-hint`));
  root.querySelector(`#${id}-gen`).addEventListener("click", () => {
    input.value = generatePassword(16);
    sync();
  });
  return input;
}

function openCreateUserModal(onSaved) {
  openModal({
    title: "Nový uživatel",
    bodyHtml: `
      <div id="usr-err"></div>
      <form id="usr-form" class="stack" novalidate>
        <div class="form-grid">
          <div class="field">
            <label for="u-name">Celé jméno</label>
            <input id="u-name" class="input" required placeholder="např. Bc. Jan Novák" autocomplete="off" />
          </div>
          <div class="field">
            <label for="u-login">Uživatelské jméno</label>
            <input id="u-login" class="input" required placeholder="např. novak" autocomplete="off" autocapitalize="none" spellcheck="false" />
          </div>
        </div>
        ${passwordField("u-pw")}
        <label class="check"><input type="checkbox" id="u-must-chg" checked /> <span>Při prvním přihlášení si uživatel zvolí vlastní heslo</span></label>
        ${rolesFieldset("u")}
      </form>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="submit" form="usr-form" class="btn btn-primary">Vytvořit účet</button>`,
    onMount(root, close) {
      const pwInp = bindPasswordField(root, "u-pw");
      root.querySelector("#usr-form").addEventListener("submit", async (e) => {
        e.preventDefault();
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
          toast("Účet je vytvořený.", "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
        }
      });
    },
  });
}

function openEditUserModal(u, currentUserId, onSaved) {
  const isSelf = u.id === currentUserId;
  openModal({
    title: `Upravit účet ${u.username}`,
    bodyHtml: `
      <div id="ue-err"></div>
      <form id="ue-form" class="stack" novalidate>
        <div class="field">
          <label for="ue-name">Celé jméno</label>
          <input id="ue-name" class="input" value="${esc(u.full_name)}" />
        </div>
        ${rolesFieldset("ue", u, isSelf)}
        <label class="check"><input type="checkbox" id="ue-active" ${u.is_active ? "checked" : ""} ${isSelf ? "disabled" : ""} /> <span>Účet je aktivní a uživatel se může přihlásit</span></label>
      </form>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="submit" form="ue-form" class="btn btn-primary">Uložit změny</button>`,
    onMount(root, close) {
      root.querySelector("#ue-form").addEventListener("submit", async (e) => {
        e.preventDefault();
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
          toast("Změny účtu jsou uložené.", "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
        }
      });
    },
  });
}

function openResetPasswordModal(u, onSaved) {
  openModal({
    title: `Nastavit nové heslo: ${u.full_name}`,
    bodyHtml: `
      <p>Uživatel bude hned odhlášen ze všech zařízení a přihlásí se až novým heslem.</p>
      <div id="rp-err"></div>
      <form id="rp-form" class="stack" novalidate>
        ${passwordField("rp-pw")}
        <label class="check"><input type="checkbox" id="rp-must-chg" checked /> <span>Po přihlášení si uživatel zvolí vlastní heslo</span></label>
      </form>
    `,
    footerHtml: `<button type="button" class="btn" data-close="1">Zrušit</button><button type="submit" form="rp-form" class="btn btn-primary">Nastavit nové heslo</button>`,
    onMount(root, close) {
      const inp = bindPasswordField(root, "rp-pw");
      root.querySelector("#rp-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = root.querySelector("#rp-err");
        errBox.innerHTML = "";
        try {
          await api.post(`/api/users/${u.id}/reset-password`, {
            new_password: inp.value,
            must_change_password: root.querySelector("#rp-must-chg").checked,
          });
          toast(`Nové heslo pro ${u.username} je nastavené.`, "ok");
          close();
          await onSaved();
        } catch (err) {
          errBox.innerHTML = errorNotice(err.message);
        }
      });
    },
  });
}

export async function renderUsers(container, ctx) {
  const res = await api.get("/api/users");
  const users = res.users || [];

  const reload = () => keepFocus(container, () => renderUsers(container, ctx));

  container.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Uživatelé</h1>
        <p>Účty platí jen v této aplikaci, s nemocničním přihlášením nejsou propojené.</p>
      </div>
      <button type="button" class="btn btn-primary" id="btn-new-user">Přidat uživatele</button>
    </div>

    <div class="sheet">
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Jméno</th><th>Role</th><th>Stav</th><th><span class="visually-hidden">Akce</span></th></tr></thead>
          <tbody>
            ${users
              .map(
                (u) => `
                <tr class="${u.is_active ? "" : "is-archived"}">
                  <td><strong>${esc(u.full_name)}</strong><div class="small soft">${esc(u.username)}</div></td>
                  <td data-label="Role"><div class="row">${roleTags(u)}</div></td>
                  <td data-label="Stav">${u.is_active ? "Aktivní" : tag("Deaktivovaný")}</td>
                  <td class="actions">
                    <button type="button" class="btn btn-quiet btn-s" data-edit-user="${u.id}" aria-label="Upravit účet ${esc(u.full_name)}">Upravit</button>
                    <button type="button" class="btn btn-quiet btn-s" data-reset-pw="${u.id}" aria-label="Nastavit nové heslo pro ${esc(u.full_name)}">Nastavit heslo</button>
                  </td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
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
