import type { TokenPair } from "@/types/api";

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";
const REFRESH_KEY = "cognexa_rt";

// Access token lives strictly in memory (never localStorage).
let accessToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;
  requestId?: string;

  constructor(message: string, status: number, code = "api_error", details?: unknown, requestId?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export function setTokens(pair: TokenPair | null): void {
  if (!pair) {
    accessToken = null;
    sessionStorage.removeItem(REFRESH_KEY);
    return;
  }
  accessToken = pair.access_token;
  sessionStorage.setItem(REFRESH_KEY, pair.refresh_token);
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getRefreshToken(): string | null {
  return sessionStorage.getItem(REFRESH_KEY);
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  const rt = getRefreshToken();
  if (!rt) return null;

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${BASE_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: rt }),
      });
      if (!res.ok) {
        setTokens(null);
        return null;
      }
      const pair = (await res.json()) as TokenPair;
      setTokens(pair);
      return pair.access_token;
    } catch {
      setTokens(null);
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const res = await fetch(`${BASE_URL}${path}`, { ...options, headers });

  if (res.status === 401 && retryOn401 && getRefreshToken()) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      return apiRequest<T>(path, options, false);
    }
  }

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let code = "http_error";
    let details: unknown;
    let requestId: string | undefined;
    try {
      const body = await res.json();
      if (body?.error) {
        msg = body.error.message || msg;
        code = body.error.code || code;
        details = body.error.details;
        requestId = body.error.request_id;
      }
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(msg, res.status, code, details, requestId);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export { refreshAccessToken };
