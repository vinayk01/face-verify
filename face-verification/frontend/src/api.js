const API = "/api";

export const session = {
  get token() { return sessionStorage.getItem("token"); },
  set token(v) { v ? sessionStorage.setItem("token", v) : sessionStorage.removeItem("token"); },
  get faceToken() { return sessionStorage.getItem("face_token"); },
  set faceToken(v) { v ? sessionStorage.setItem("face_token", v) : sessionStorage.removeItem("face_token"); },
  clear() { sessionStorage.clear(); },
};

export async function api(path, { method = "GET", json, form, faceToken, skipAuth = false } = {}) {
  const headers = {};
  if (!skipAuth && session.token) headers.Authorization = `Bearer ${session.token}`;
  if (faceToken) headers["X-Face-Token"] = faceToken;
  if (json) headers["Content-Type"] = "application/json";
  const res = await fetch(API + path, { method, headers, body: json ? JSON.stringify(json) : form });
  const data = await res.json().catch(() => ({}));
  if (!res.ok && !("ok" in data)) {
    const d = data.detail;
    const err = new Error(typeof d === "string" ? d : `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}
