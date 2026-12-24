export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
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
    throw new ApiError("Nelze se spojit se serverem aplikace RM.", 0);
  }

  const contentType = res.headers.get("content-type") || "";
  if (!res.ok) {
    let msg = `Chyba požadavku (${res.status})`;
    let data = null;
    if (contentType.includes("application/json")) {
      try {
        data = await res.json();
        if (typeof data.detail === "string") {
          msg = data.detail;
        } else if (Array.isArray(data.detail) && data.detail.length > 0) {
          msg = data.detail.map((d) => d.msg || String(d)).join("; ");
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
