import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";
import { getJson } from "./api";
import { stageOf, type Stage } from "./format";
import type { Analytics, Health, Participant } from "./types";
import { useResource, type Resource } from "./useResource";

/** The organization's recipients and health, loaded once and shared by every screen. */
interface Workspace {
  people: Resource<Participant[]>;
  analytics: Resource<Analytics>;
  health: Resource<Health>;
  counts: Record<Stage, number> & { total: number };
  refreshAll: () => Promise<void>;
}

const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace(): Workspace {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace outside WorkspaceProvider");
  return ctx;
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const people = useResource(() => getJson<Participant[]>("/status"));
  const analytics = useResource(() => getJson<Analytics>("/analytics"));
  const health = useResource(() => getJson<Health>("/health", false));

  const counts = useMemo(() => {
    const c = { pending: 0, failed: 0, sent: 0, opened: 0, claimed: 0, revoked: 0, expired: 0, total: 0 };
    for (const p of people.data ?? []) {
      c[stageOf(p)] += 1;
      c.total += 1;
    }
    // The stages partition the list: every recipient is in exactly one.
    console.assert(
      c.pending + c.failed + c.sent + c.opened + c.claimed + c.revoked + c.expired === c.total,
      "stage counts must sum to the recipient total",
    );
    return c;
  }, [people.data]);

  const { reload: rp } = people;
  const { reload: ra } = analytics;
  const { reload: rh } = health;
  const refreshAll = useCallback(async () => {
    await Promise.all([rp(), ra(), rh()]);
  }, [rp, ra, rh]);

  return (
    <WorkspaceContext.Provider value={{ people, analytics, health, counts, refreshAll }}>{children}</WorkspaceContext.Provider>
  );
}
