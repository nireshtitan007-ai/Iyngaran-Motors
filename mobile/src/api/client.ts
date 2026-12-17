import * as SecureStore from "expo-secure-store";

const API_BASE =
  process.env.EXPO_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") || "http://10.0.2.2:8000/api/v1";

const ACCESS_KEY = "im_mob_access";
const REFRESH_KEY = "im_mob_refresh";
const BIZ_KEY = "im_mob_biz";

export const mobileAuthStorage = {
  getAccessToken: () => SecureStore.getItemAsync(ACCESS_KEY),
  getRefreshToken: () => SecureStore.getItemAsync(REFRESH_KEY),
  getBusinessId: () => SecureStore.getItemAsync(BIZ_KEY),
  setSession: async (access: string, refresh: string, businessId?: string) => {
    await SecureStore.setItemAsync(ACCESS_KEY, access);
    await SecureStore.setItemAsync(REFRESH_KEY, refresh);
    if (businessId) await SecureStore.setItemAsync(BIZ_KEY, businessId);
  },
  setBusinessId: (businessId: string) => SecureStore.setItemAsync(BIZ_KEY, businessId),
  clear: async () => {
    await SecureStore.deleteItemAsync(ACCESS_KEY);
    await SecureStore.deleteItemAsync(REFRESH_KEY);
    await SecureStore.deleteItemAsync(BIZ_KEY);
  },
};

export async function mobileApi<T>(
  path: string,
  options: RequestInit & { requireTenant?: boolean; skipAuth?: boolean } = {}
): Promise<T> {
  const { requireTenant = false, skipAuth = false, headers: customHeaders, ...rest } = options;
  const h: Record<string, string> = {
    "Content-Type": "application/json",
    ...(customHeaders as Record<string, string> | undefined),
  };
  if (!skipAuth) {
    const token = await mobileAuthStorage.getAccessToken();
    if (token) h["Authorization"] = `Bearer ${token}`;
  }
  if (requireTenant) {
    const bizId = await mobileAuthStorage.getBusinessId();
    if (bizId) h["X-Business-Id"] = bizId;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...rest, headers: h });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(body?.error?.message || `HTTP ${res.status}`);
  }
  return body as T;
}
