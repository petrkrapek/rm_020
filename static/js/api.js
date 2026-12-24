export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

const FIELD_LABELS = {
  username: "Uživatelské jméno",
  full_name: "Celé jméno",
  password: "Heslo",
  current_password: "Současné heslo",
  new_password: "Nové heslo",
  name: "Název skupiny",
  title: "Název scénáře",
  description: "Popis",
  steps: "Postup",
  expected_result: "Očekávaný výsledek",
  version_number: "Číslo verze",
  note: "Poznámka",
  hd_link: "Požadavek v helpdesku",
  reason: "Důvod změny",
  approved_by: "Jméno schvalovatele",
  approved_at: "Datum schválení",
};

/** Přeloží anglickou chybu validace (HTTP 422) na větu, podle které jde pole opravit. */
function validationMessage(d) {
  const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : null;
  const label = FIELD_LABELS[field] || "Formulář";
  if (d.type === "string_too_short") {
    const min = (d.ctx && d.ctx.min_length) || 1;
    return min > 1 ? `${label}: zadejte alespoň ${min} ${min < 5 ? "znaky" : "znaků"}.` : `${label}: vyplňte toto pole.`;
  }
  if (d.type === "string_too_long") {
    return `${label}: zkraťte text na nejvýše ${d.ctx ? d.ctx.max_length : "povolený počet"} znaků.`;
  }
  return `${label}: zkontrolujte zadanou hodnotu.`;
}

export async function apiRequest(url, options = {}) {
  const opts = {
    credentials: "same-origin",
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(options.headers || {}),
    },
  };
  if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
  }

  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    throw new ApiError("Server neodpovídá. Zkontrolujte připojení k nemocniční síti a zkuste to znovu.", 0);
  }

  const contentType = res.headers.get("content-type") || "";
  if (!res.ok) {
    let msg = `Server požadavek nezpracoval (chyba ${res.status}). Zkuste to znovu, a pokud se chyba opakuje, kontaktujte administrátora.`;
    let data = null;
    if (contentType.includes("application/json")) {
      try {
        data = await res.json();
        if (typeof data.detail === "string") {
          msg = data.detail;
        } else if (Array.isArray(data.detail) && data.detail.length > 0) {
          msg = data.detail.map(validationMessage).join(" ");
        }
      } catch {
        // keep default
      }
    }
    if (res.status === 401 && url !== "/api/auth/login" && url !== "/api/auth/me") {
      window.dispatchEvent(new CustomEvent("rm:unauthorized"));
    }
    throw new ApiError(msg, res.status, data);
  }

  if (contentType.includes("application/json")) {
    return res.json();
  }
  return res;
}

export const api = {
  get: (url) => apiRequest(url, { method: "GET" }),
  post: (url, body) => apiRequest(url, { method: "POST", body }),
  put: (url, body) => apiRequest(url, { method: "PUT", body }),
  patch: (url, body) => apiRequest(url, { method: "PATCH", body }),
  del: (url) => apiRequest(url, { method: "DELETE" }),
  upload: (url, file) => {
    const fd = new FormData();
    fd.append("file", file);
    return apiRequest(url, { method: "POST", body: fd });
  },
};
