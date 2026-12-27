import { create } from "zustand";
import { api } from "../lib/api";

interface AuthUser {
  username: string;
  role: "user" | "poweruser";
}

function extractError(err: any): string {
  if (!err) return "";
  if (typeof err.detail === "string") return err.detail;
  return err.detail?.error?.message || err.detail?.message || "";
}

interface AuthStore {
  token: string | null;
  user: AuthUser | null;
  loading: boolean;
  error: string | null;

  login: (username: string, password: string) => Promise<boolean>;
  register: (username: string, password: string) => Promise<boolean>;
  logout: () => void;
  checkAuth: () => Promise<boolean>;
  clearError: () => void;
}

export const useAuthStore = create<AuthStore>((set) => ({
  token: null,
  user: null,
  loading: false,
  error: null,

  login: async (username, password) => {
    set({ loading: true, error: null });
    try {
      const res = await api("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!res.ok) {
        const err = await res.json();
        set({ loading: false, error: extractError(err) || "Accesso non riuscito" });
        return false;
      }
      const data = await res.json();
      set({
        token: data.token,
        user: { username: data.username, role: data.role },
        loading: false,
        error: null,
      });
      return true;
    } catch {
      set({ loading: false, error: "Errore di connessione" });
      return false;
    }
  },

  register: async (username, password) => {
    set({ loading: true, error: null });
    try {
      const res = await api("/api/v1/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!res.ok) {
        const err = await res.json();
        set({ loading: false, error: extractError(err) || "Registrazione non riuscita" });
        return false;
      }
      const data = await res.json();
      set({
        token: data.token,
        user: { username: data.username, role: data.role },
        loading: false,
        error: null,
      });
      return true;
    } catch {
      set({ loading: false, error: "Errore di connessione" });
      return false;
    }
  },

  logout: async () => {
    try {
      await api("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // best effort
    }
    set({ token: null, user: null, error: null });
  },

  checkAuth: async () => {
    try {
      const res = await api("/api/v1/auth/me");
      if (!res.ok) {
        set({ token: null, user: null });
        return false;
      }
      const data = await res.json();
      set({ user: { username: data.username, role: data.role } });
      return true;
    } catch {
      return false;
    }
  },

  clearError: () => set({ error: null }),
}));
