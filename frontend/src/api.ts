/** Thin fetch wrapper for the Sukat API. */

// In development Vite proxies /api to Django, so paths stay relative. In
// production the dashboard (Cloudflare Pages) and the API (Render) live on
// different hosts, and VITE_API_URL is the API's address.
export const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

export class UnauthorizedError extends Error {
  constructor() {
    super("Your session has expired. Please sign in again.");
    this.name = "UnauthorizedError";
  }
}

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, body: unknown) {
    super(`API error ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

async function authorisedFetch(path: string, token: string, accept: string): Promise<Response> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { Authorization: `Token ${token}`, Accept: accept },
  });
  if (response.status === 401) throw new UnauthorizedError();
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => null));
  return response;
}

export async function apiGet<T>(path: string, token: string): Promise<T> {
  const response = await authorisedFetch(path, token, "application/json");
  return response.json() as Promise<T>;
}

/** POST / PATCH / DELETE with the token. Returns the JSON body (or null for 204). */
export async function apiSend<T>(
  method: "POST" | "PATCH" | "DELETE",
  path: string,
  token: string,
  body?: unknown,
): Promise<T | null> {
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { Authorization: `Token ${token}`, "Content-Type": "application/json", Accept: "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401) throw new UnauthorizedError();
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => null));
  return response.status === 204 ? null : ((await response.json()) as T);
}

/** The first validation message in a DRF error body, for showing to people. */
export function firstError(error: unknown): string {
  if (error instanceof ApiError && error.body && typeof error.body === "object") {
    const messages = Object.values(error.body as Record<string, unknown>).flat();
    if (typeof messages[0] === "string") return messages[0];
  }
  return "Something went wrong. Try again.";
}

/** Fetch a file from the API (it needs the token header, so a plain link won't do) and save it. */
export async function apiDownload(path: string, token: string, filename: string): Promise<{ truncated: boolean }> {
  const response = await authorisedFetch(path, token, "text/csv");
  saveBlob(await response.blob(), filename);
  return { truncated: response.headers.get("X-Truncated") === "true" };
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

const UNREACHABLE = "Can't reach the server right now. The free server sleeps when idle, so try again in a minute.";

export async function login(username: string, password: string): Promise<string> {
  const response = await fetch(`${API_BASE}/api/auth/token/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  }).catch(() => null);
  // 400 means the credentials were rejected; anything else is a server or
  // network problem, and saying "wrong password" then would mislead.
  if (response?.status === 400) throw new Error("Wrong username or password.");
  if (!response?.ok) throw new Error(UNREACHABLE);
  const body = (await response.json()) as { token: string };
  return body.token;
}

/** Sign in as the shared, read-only demo account. */
export async function demoLogin(): Promise<string> {
  const response = await fetch(`${API_BASE}/api/auth/demo/`, { method: "POST" }).catch(() => null);
  if (response?.status === 429) throw new Error("Too many sign-ins from here. Wait a minute and try again.");
  if (!response?.ok) throw new Error(UNREACHABLE);
  const body = (await response.json()) as { token: string };
  return body.token;
}
