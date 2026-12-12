import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { apiRequest, getRefreshToken, refreshAccessToken, setTokens } from "@/lib/api";
import type { RoleName, TokenPair, User } from "@/types/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (payload: { email: string; password: string; full_name: string; role: "student" | "teacher" }) => Promise<void>;
  logout: () => Promise<void>;
  hasRole: (...roles: RoleName[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const loadMe = useCallback(async () => {
    try {
      if (getRefreshToken()) {
        const tok = await refreshAccessToken();
        if (tok) {
          const me = await apiRequest<User>("/auth/me");
          setUser(me);
          return;
        }
      }
      setUser(null);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMe();
  }, [loadMe]);

  const login = async (email: string, password: string): Promise<User> => {
    const pair = await apiRequest<TokenPair>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }, false);
    setTokens(pair);
    const me = await apiRequest<User>("/auth/me");
    setUser(me);
    return me;
  };

  const register = async (payload: { email: string; password: string; full_name: string; role: "student" | "teacher" }) => {
    await apiRequest<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }, false);
  };

  const logout = async () => {
    const rt = getRefreshToken();
    try {
      if (rt) {
        await apiRequest<void>("/auth/logout", {
          method: "POST",
          body: JSON.stringify({ refresh_token: rt }),
        }, false);
      }
    } finally {
      setTokens(null);
      setUser(null);
    }
  };

  const hasRole = useCallback(
    (...roles: RoleName[]) => {
      if (!user) return false;
      if (user.roles.includes("platform_admin")) return true;
      return roles.some((r) => user.roles.includes(r));
    },
    [user],
  );

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function defaultRouteForRoles(roles: RoleName[]): string {
  if (roles.includes("platform_admin")) return "/platform";
  if (roles.includes("institution_admin")) return "/institution";
  if (roles.includes("teacher")) return "/teacher";
  return "/student";
}

export function ProtectedRoute({ children, allowedRoles }: { children: React.ReactNode; allowedRoles?: RoleName[] }) {
  const { user, loading, hasRole } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-brand-600 border-t-transparent" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles && !hasRole(...allowedRoles)) {
    return <Navigate to={defaultRouteForRoles(user.roles)} replace />;
  }

  return <>{children}</>;
}
