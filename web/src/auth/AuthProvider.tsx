import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router-dom";

import {
  api,
  refreshSession,
  setAccessToken,
  setSessionExpiredHandler,
} from "@/api/client";
import { normalizeApiError } from "@/api/errors";
import type { components } from "@/api/schema";

export type UserOut = components["schemas"]["UserOut"];
export type RegisterInput = components["schemas"]["RegisterRequest"];
export type LoginInput = components["schemas"]["LoginRequest"];

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: UserOut | null;
  login: (input: LoginInput) => Promise<UserOut>;
  register: (input: RegisterInput) => Promise<UserOut>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [bootstrapped, setBootstrapped] = useState(false);
  const [hasToken, setHasToken] = useState(false);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      const { data, error } = await api.GET("/v1/auth/me");
      if (error) throw normalizeApiError(error);
      return data;
    },
    enabled: bootstrapped && hasToken,
    retry: false,
    staleTime: 60_000,
  });

  useEffect(() => {
    let active = true;
    refreshSession().then((tok) => {
      if (!active) return;
      setHasToken(Boolean(tok));
      setBootstrapped(true);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setSessionExpiredHandler(() => {
      setAccessToken(null);
      setHasToken(false);
      queryClient.clear();
      const next = encodeURIComponent(location.pathname + location.search);
      navigate(`/login?reason=expired&next=${next}`, { replace: true });
    });
    return () => setSessionExpiredHandler(null);
  }, [location.pathname, location.search, navigate, queryClient]);

  const login = useCallback(
    async (input: LoginInput) => {
      const { data, error } = await api.POST("/v1/auth/login", { body: input });
      if (error) throw normalizeApiError(error);
      setAccessToken(data.access_token);
      setHasToken(true);
      queryClient.setQueryData(["me"], data.user);
      return data.user;
    },
    [queryClient],
  );

  const register = useCallback(
    async (input: RegisterInput) => {
      const { data, error } = await api.POST("/v1/auth/register", {
        body: input,
      });
      if (error) throw normalizeApiError(error);
      setAccessToken(data.access_token);
      setHasToken(true);
      queryClient.setQueryData(["me"], data.user);
      return data.user;
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    try {
      await api.POST("/v1/auth/logout");
    } finally {
      setAccessToken(null);
      setHasToken(false);
      queryClient.clear();
      navigate("/login", { replace: true });
    }
  }, [navigate, queryClient]);

  const refreshMe = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  }, [queryClient]);

  let status: AuthStatus = "loading";
  if (bootstrapped) {
    if (!hasToken) status = "unauthenticated";
    else if (meQuery.isSuccess) status = "authenticated";
    else if (meQuery.isError) status = "unauthenticated";
  }

  return (
    <AuthContext.Provider
      value={{
        status,
        user: status === "authenticated" ? (meQuery.data ?? null) : null,
        login,
        register,
        logout,
        refreshMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
