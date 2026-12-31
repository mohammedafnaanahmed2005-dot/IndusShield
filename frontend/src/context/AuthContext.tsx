import React, { createContext, useContext, useEffect, useState } from "react";
import { api } from "../services/api";
import { UserInfo } from "../types";

interface AuthContextValue {
  user: UserInfo | null;
  sessionId: string | null;
  loading: boolean;
  setAuth: (token: string, refreshToken: string, sessionId: string, user: UserInfo) => void;
  refreshMe: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  sessionId: null,
  loading: true,
  setAuth: () => {},
  refreshMe: async () => {},
  logout: async () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(() => localStorage.getItem("session_id"));
  const [loading, setLoading] = useState(true);

  const refreshMe = async () => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const { data } = await api.get("/api/auth/me");
      setUser(data);
      if (data.session?.id) {
        setSessionId(data.session.id);
        localStorage.setItem("session_id", data.session.id);
      }
    } catch {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      localStorage.removeItem("session_id");
      setUser(null);
      setSessionId(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshMe();
  }, []);

  const setAuth = (token: string, refreshToken: string, sid: string, u: UserInfo) => {
    localStorage.setItem("access_token", token);
    localStorage.setItem("refresh_token", refreshToken);
    localStorage.setItem("session_id", sid);
    setSessionId(sid);
    setUser(u);
  };

  const logout = async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      // ignore network error on logout
    }
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("session_id");
    setUser(null);
    setSessionId(null);
  };

  return (
    <AuthContext.Provider value={{ user, sessionId, loading, setAuth, refreshMe, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
