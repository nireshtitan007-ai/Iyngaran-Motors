const API_BASE =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000/api/v1";

export interface ApiErrorShape {
  error?: {
    code?: string;
    message?: string;
    details?: Record<string, unknown>;
  };
}

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const ACCESS_KEY = "im_access_token";
const REFRESH_KEY = "im_refresh_token";
const BUSINESS_KEY = "im_active_business_id";

export const tokenStorage = {
  getAccessToken: () => localStorage.getItem(ACCESS_KEY),
  getRefreshToken: () => localStorage.getItem(REFRESH_KEY),
  getActiveBusinessId: () => localStorage.getItem(BUSINESS_KEY),
  setTokens: (access: string, refresh: string) => {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  setActiveBusinessId: (bizId: string) => {
    localStorage.setItem(BUSINESS_KEY, bizId);
  },
  clear: () => {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(BUSINESS_KEY);
  },
};

let refreshingPromise: Promise<string | null> | null = null;

async function attemptRefresh(): Promise<string | null> {
  const refreshToken = tokenStorage.getRefreshToken();
  if (!refreshToken) return null;

  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!res.ok) {
    tokenStorage.clear();
    return null;
  }
  const data = await res.json();
  tokenStorage.setTokens(data.access_token, data.refresh_token);
  return data.access_token as string;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { requireTenant?: boolean; skipAuth?: boolean } = {}
): Promise<T> {
  const { requireTenant = false, skipAuth = false, headers: customHeaders, ...rest } = options;

  const buildHeaders = (accessToken: string | null): HeadersInit => {
    const h: Record<string, string> = {
      "Content-Type": "application/json",
      ...(customHeaders as Record<string, string> | undefined),
    };
    if (!skipAuth && accessToken) {
      h["Authorization"] = `Bearer ${accessToken}`;
    }
    if (requireTenant) {
      const bizId = tokenStorage.getActiveBusinessId();
      if (bizId) {
        h["X-Business-Id"] = bizId;
      }
    }
    return h;
  };

  let token = tokenStorage.getAccessToken();
  let res = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers: buildHeaders(token),
  });

  if (res.status === 401 && !skipAuth && tokenStorage.getRefreshToken()) {
    if (!refreshingPromise) {
      refreshingPromise = attemptRefresh().finally(() => {
        refreshingPromise = null;
      });
    }
    const newToken = await refreshingPromise;
    if (newToken) {
      res = await fetch(`${API_BASE}${path}`, {
        ...rest,
        headers: buildHeaders(newToken),
      });
    }
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = body as ApiErrorShape;
    throw new ApiClientError(
      err?.error?.message || `Request failed (${res.status})`,
      res.status,
      err?.error?.code || "http_error"
    );
  }

  return body as T;
}
