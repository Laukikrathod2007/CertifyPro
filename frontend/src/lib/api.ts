// Thin client for the FastAPI backend. Every protected call carries the bearer token kept in
// localStorage (the backend's chosen model, see app/main.py /auth/login). A 401 clears the token
// and tells the auth layer to show the sign-in screen.

const TOKEN_KEY = "certifypro_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}
export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Unauthorized = () => void;
let onUnauthorized: Unauthorized = () => {};
export function setUnauthorizedHandler(handler: Unauthorized): void {
  onUnauthorized = handler;
}

function detailToMessage(detail: unknown, fallback: string): string {
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg}]
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : String(d)))
      .join(" ");
  }
  if (typeof detail === "object" && detail && "message" in detail) return String((detail as { message: unknown }).message);
  return fallback;
}

async function request(path: string, init: RequestInit = {}, auth = true): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (auth && token) headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers });
  } catch {
    throw new ApiError(0, "Can't reach the CertifyPro server. Check that it is running, then try again.");
  }
  if (res.status === 401 && auth) {
    clearToken();
    onUnauthorized();
  }
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.clone().json();
      message = detailToMessage(body?.detail, message);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return res;
}

export async function getJson<T>(path: string, auth = true): Promise<T> {
  const res = await request(path, {}, auth);
  return (await res.json()) as T;
}

export async function sendJson<T>(path: string, method: string, body?: unknown, auth = true): Promise<T> {
  const res = await request(
    path,
    {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    auth,
  );
  const text = await res.text();
  return (text ? JSON.parse(text) : {}) as T;
}

export async function sendFile<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  const res = await request(path, { method: "POST", body: form });
  return (await res.json()) as T;
}

export async function getBlob(path: string): Promise<Blob> {
  const res = await request(path);
  return res.blob();
}

/** Fetch an authenticated file and hand it to the browser as a download. */
export async function downloadBlob(path: string, filename: string): Promise<void> {
  const blob = await getBlob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
