let token: string | null = sessionStorage.getItem("miftah_token");
export const setToken = (t: string | null) => { token = t; t ? sessionStorage.setItem("miftah_token", t) : sessionStorage.removeItem("miftah_token"); };
export const hasToken = () => !!token;

export class ApiError extends Error { constructor(public status: number, msg: string) { super(msg); } }

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* ignore */ }
    if (res.status === 401 && path !== "/api/auth/login") { setToken(null); window.location.reload(); }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}
