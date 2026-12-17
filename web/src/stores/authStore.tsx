import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, tokenStorage } from "../api/client";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  mobile_number?: string | null;
  is_platform_super_admin: boolean;
  status: string;
}

export interface MembershipSummary {
  business_id: string;
  business_name: string;
  business_slug: string;
  role_key: string;
  branch_ids: string[];
  status: string;
}

interface AuthContextValue {
  user: UserProfile | null;
  memberships: MembershipSummary[];
  activeBusiness: MembershipSummary | null;
  loading: boolean;
  refreshMe: () => Promise<void>;
  selectBusiness: (businessId: string) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [memberships, setMemberships] = useState<MembershipSummary[]>([]);
  const [activeBusinessId, setActiveBusinessId] = useState<string | null>(
    tokenStorage.getActiveBusinessId()
  );
  const [loading, setLoading] = useState(true);

  const refreshMe = useCallback(async () => {
    const token = tokenStorage.getAccessToken();
    if (!token) {
      setUser(null);
      setMemberships([]);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest<{ user: UserProfile; memberships: MembershipSummary[] }>(
        "/auth/me"
      );
      setUser(me.user);
      setMemberships(me.memberships);

      const currentBiz = tokenStorage.getActiveBusinessId();
      const validCurrent = me.memberships.find((m) => m.business_id === currentBiz);
      if (validCurrent) {
        setActiveBusinessId(validCurrent.business_id);
      } else if (me.memberships.length > 0) {
        const firstId = me.memberships[0].business_id;
        tokenStorage.setActiveBusinessId(firstId);
        setActiveBusinessId(firstId);
      } else {
        setActiveBusinessId(null);
      }
    } catch {
      tokenStorage.clear();
      setUser(null);
      setMemberships([]);
      setActiveBusinessId(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const selectBusiness = useCallback((businessId: string) => {
    tokenStorage.setActiveBusinessId(businessId);
    setActiveBusinessId(businessId);
  }, []);

  const logout = useCallback(async () => {
    const refreshToken = tokenStorage.getRefreshToken();
    if (refreshToken) {
      await apiRequest("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken }),
      }).catch(() => undefined);
    }
    tokenStorage.clear();
    setUser(null);
    setMemberships([]);
    setActiveBusinessId(null);
  }, []);

  const activeBusiness =
    memberships.find((m) => m.business_id === activeBusinessId) ?? null;

  return (
    <AuthContext.Provider
      value={{ user, memberships, activeBusiness, loading, refreshMe, selectBusiness, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
