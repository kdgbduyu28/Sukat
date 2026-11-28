import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

const STORAGE_KEY = "sukat.token";

// localStorage can be unavailable (private windows, blocked storage); the app
// still works then, the user just signs in again after a reload.
function readToken(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeToken(token: string | null) {
  try {
    if (token) localStorage.setItem(STORAGE_KEY, token);
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore: see readToken
  }
}

interface AuthState {
  token: string | null;
  setToken: (token: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(readToken);

  const setToken = useCallback((value: string) => {
    writeToken(value);
    setTokenState(value);
  }, []);

  const logout = useCallback(() => {
    writeToken(null);
    setTokenState(null);
  }, []);

  const value = useMemo(() => ({ token, setToken, logout }), [token, setToken, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside <AuthProvider>");
  return auth;
}
