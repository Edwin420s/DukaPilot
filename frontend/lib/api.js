const TOKEN_STORAGE_KEY = "dukapilot_token";
const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "/api/v1";

export function getStoredToken() {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

export function setStoredToken(token) {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export async function apiRequest(path, options = {}) {
  const { method = "GET", body, headers = {}, idempotencyKey, isFormData = false } = options;
  const reqHeaders = { ...headers };

  const token = getStoredToken();
  if (token && !reqHeaders.Authorization) {
    reqHeaders.Authorization = `Bearer ${token}`;
  }
  if (!isFormData && body !== undefined && !reqHeaders["Content-Type"]) {
    reqHeaders["Content-Type"] = "application/json";
  }
  if (idempotencyKey) {
    reqHeaders["Idempotency-Key"] = idempotencyKey;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: reqHeaders,
    credentials: "include",
    body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
  });

  if (!res.ok) {
    let errMsg = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      if (errData?.detail) errMsg = typeof errData.detail === "string" ? errData.detail : JSON.stringify(errData.detail);
    } catch {
      // ignore json parse failure
    }
    const err = new Error(errMsg);
    err.status = res.status;
    throw err;
  }

  const ctype = res.headers.get("content-type") || "";
  if (ctype.includes("application/json")) {
    return res.json();
  }
  return res;
}

export async function downloadFileFromApi(downloadPath, fallbackFilename) {
  const token = getStoredToken();
  const url = downloadPath.startsWith("/api/v1") ? downloadPath : `${API_BASE}${downloadPath}`;
  const res = await fetch(url, {
    credentials: "include",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error("Could not download file right now.");
  }
  const blob = await res.blob();
  const blobUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = fallbackFilename || "dukapilot_export";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}
