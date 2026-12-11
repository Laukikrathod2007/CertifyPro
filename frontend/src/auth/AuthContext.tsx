import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { clearToken, getJson, getToken, setToken, setUnauthorizedHandler } from "../lib/api";
import type { Organization, User } from "../lib/types";

type Phase = "checking" | "signed-out" | "needs-org" | "ready" | "offline";

interface AuthState {
  phase: Phase;
  setupRequired: boolean;
  user: User | null;
  org: Organization | null;
  offlineMessage: string | null;
  signIn: (token: string) => Promise<void>;
  signOut: () => void;
  setOrg: (org: Organization) => void;
  retry: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [phase, setPhase] = useState<Phase>("checking");
  const [setupRequired, setSetupRequired] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrgState] = useState<Organization | null>(null);
  const [offlineMessage, setOfflineMessage] = useState<string | null>(null);

  const resolve = useCallback(async () => {
    setPhase("checking");
    try {
      if (!getToken()) {
        const s = await getJson<{ setup_required: boolean }>("/auth/setup-required", false);
        setSetupRequired(s.setup_required);
        setPhase("signed-out");
        return;
      }
      const me = await getJson<User>("/auth/me");
      setUser(me);
      const o = await getJson<{ organization: Organization | null; setup_required: boolean }>("/organizations/me");
      setOrgState(o.organization);
      setPhase(o.organization ? "ready" : "needs-org");
    } catch (e) {
      const status = (e as { status?: number }).status;
      if (status === 401 || status === 403) {
        clearToken();
        try {
          const s = await getJson<{ setup_required: boolean }>("/auth/setup-required", false);
          setSetupRequired(s.setup_required);
        } catch {
          /* keep the sign-in screen */
        }
        setPhase("signed-out");
      } else {
        setOfflineMessage(e instanceof Error ? e.message : String(e));
        setPhase("offline");
      }
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      setOrgState(null);
      setSetupRequired(false);
      setPhase("signed-out");
    });
    void resolve();
  }, [resolve]);

  const signIn = useCallback(
    async (token: string) => {
      setToken(token);
      await resolve();
    },
    [resolve],
  );

  const signOut = useCallback(() => {
    clearToken();
    setUser(null);
    setOrgState(null);
    setSetupRequired(false);
    setPhase("signed-out");
  }, []);

  const setOrg = useCallback((o: Organization) => {
    setOrgState(o);
    setPhase("ready");
  }, []);

  return (
    <AuthContext.Provider
      value={{ phase, setupRequired, user, org, offlineMessage, signIn, signOut, setOrg, retry: () => void resolve() }}
    >
      {children}
    </AuthContext.Provider>
  );
}
