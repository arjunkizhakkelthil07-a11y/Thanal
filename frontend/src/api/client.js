const API_BASE = import.meta.env.VITE_API_BASE || "";

export async function apiRequest(path, { method = "GET", body, token } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body && typeof body === "object") headers["Content-Type"] = "application/json";

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    credentials: "include",
  });
  const ct = res.headers.get("content-type") || "";
  if (!res.ok) {
    const errPayload = ct.includes("json") ? await res.json().catch(() => ({})) : {};
    const err = new Error(errPayload.error || errPayload.detail || `Request failed (${res.status})`);
    err.status = res.status;
    err.code = errPayload.code;
    throw err;
  }
  return ct.includes("json") ? res.json() : res;
}
