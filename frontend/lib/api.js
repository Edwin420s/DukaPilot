const CSRF_COOKIE_NAME = "dukapilot_csrf";
const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "/api/v1";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function getCsrfToken() {
  if (typeof document === "undefined") return "";
  const prefix = `${CSRF_COOKIE_NAME}=`;
  const parts = document.cookie.split(";");
  for (const raw of parts) {
    const item = raw.trim();
    if (item.startsWith(prefix)) {
      return decodeURIComponent(item.slice(prefix.length));
    }
  }
  return "";
}

export async function apiRequest(path, options = {}) {
  const { method = "GET", body, headers = {}, idempotencyKey, isFormData = false } = options;
  const upperMethod = method.toUpperCase();
  const reqHeaders = { ...headers };

  // Browser authentication relies exclusively on HTTP-only server-managed session cookies.
  // Attach double-submit CSRF token on all state-changing requests.
  if (UNSAFE_METHODS.has(upperMethod) && !reqHeaders["X-CSRF-Token"]) {
    const csrf = getCsrfToken();
    if (csrf) {
      reqHeaders["X-CSRF-Token"] = csrf;
    }
  }

  if (!isFormData && body !== undefined && !reqHeaders["Content-Type"]) {
    reqHeaders["Content-Type"] = "application/json";
  }
  if (idempotencyKey) {
    reqHeaders["Idempotency-Key"] = idempotencyKey;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method: upperMethod,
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
  const url = downloadPath.startsWith("/api/v1") ? downloadPath : `${API_BASE}${downloadPath}`;
  const res = await fetch(url, {
    credentials: "include",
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
