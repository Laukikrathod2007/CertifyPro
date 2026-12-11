import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BlockError, Sk } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { Avatar, RecipientDrawer, StagePill } from "../../components/Recipients";
import { TitleRow } from "../../components/Shell";
import { ago, int, personName, stageOf, type Stage } from "../../lib/format";
import type { Participant } from "../../lib/types";
import { useWorkspace } from "../../lib/workspace";

type Filter = "all" | "pending" | "delivered" | "claimed" | "failed" | "inactive";

const filters: { id: Filter; label: string; stages: Stage[] | null }[] = [
  { id: "all", label: "Everyone", stages: null },
  { id: "pending", label: "Not sent yet", stages: ["pending"] },
  { id: "delivered", label: "Delivered, not claimed", stages: ["sent", "opened"] },
  { id: "claimed", label: "Claimed", stages: ["claimed"] },
  { id: "failed", label: "Send failed", stages: ["failed"] },
  { id: "inactive", label: "Revoked or expired", stages: ["revoked", "expired"] },
];

const PAGE = 50;

function lastActivity(p: Participant): string | null {
  return p.claimed_at ?? p.email_opened_at ?? p.last_sent_at ?? p.created_at;
}

export function RecipientsList() {
  const { people, refreshAll } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const filter = (params.get("stage") as Filter) || "all";
  const eventFilter = params.get("event") ?? "";
  const [limit, setLimit] = useState(PAGE);
  const [picked, setPicked] = useState<number | null>(null);

  const list = people.data ?? [];
  const events = useMemo(() => [...new Set(list.map((p) => p.event_name).filter(Boolean) as string[])].sort(), [list]);

  // Counts follow the search and event scope, then the stage filter narrows the rows.
  const scoped = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return list.filter((p) => {
      if (eventFilter && p.event_name !== eventFilter) return false;
      if (!needle) return true;
      return personName(p).toLowerCase().includes(needle) || p.name.toLowerCase().includes(needle) || (p.email ?? "").toLowerCase().includes(needle);
    });
  }, [list, q, eventFilter]);

  const countFor = (f: (typeof filters)[number]) => (f.stages ? scoped.filter((p) => f.stages!.includes(stageOf(p))).length : scoped.length);
  const active = filters.find((f) => f.id === filter) ?? filters[0];
  const rows = active.stages ? scoped.filter((p) => active.stages!.includes(stageOf(p))) : scoped;
  const shown = rows.slice(0, limit);

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
    setLimit(PAGE);
  };

  const pickedPerson = picked != null ? list.find((p) => p.id === picked) : undefined;
  const loading = people.loading && !people.data;

  return (
    <>
      <TitleRow
        title="Recipients"
        sub={loading ? <Sk w={240} h={16} /> : `${int(list.length)} people across ${int(events.length || (list.length ? 1 : 0))} ${events.length === 1 ? "event" : "events"}.`}
        actions={
          <Link className="btn" to="/upload">
            <Icon name="import" /> Import
          </Link>
        }
      />

      <div className="counts" style={{ ["--n" as string]: filters.length }} role="group" aria-label="Filter by stage">
        {filters.map((f) => (
          <button key={f.id} className="count-card" aria-pressed={filter === f.id} onClick={() => set("stage", f.id === "all" ? "" : f.id)}>
            <span>{f.label}</span>
            <b>{loading ? "—" : int(countFor(f))}</b>
          </button>
        ))}
      </div>

      <section className="panel" aria-labelledby="list-title">
        <header style={{ flexWrap: "wrap" }}>
          <h2 id="list-title">
            {active.label} <span className="faint num" style={{ fontWeight: 400 }}>{int(rows.length)}</span>
          </h2>
          <div className="row" style={{ flexWrap: "wrap" }}>
            <div className="search" style={{ width: 260 }}>
              <Icon name="search" />
              <label className="visually-hidden" htmlFor="list-search">
                Search recipients
              </label>
              <input id="list-search" value={q} onChange={(e) => set("q", e.target.value)} placeholder="Name or email" style={{ background: "var(--sunken)", paddingRight: 14 }} />
            </div>
            {events.length > 0 ? (
              <select className="select input-sm" style={{ width: 200, height: 36 }} value={eventFilter} onChange={(e) => set("event", e.target.value)} aria-label="Event">
                <option value="">All events</option>
                {events.map((e) => (
                  <option key={e} value={e}>
                    {e}
                  </option>
                ))}
              </select>
            ) : null}
          </div>
        </header>

        {people.error && !people.data ? (
          <BlockError message="Couldn't load recipients." onRetry={people.reload} updatedAt={people.updatedAt} />
        ) : (
          <div className="table-wrap">
            <table className="data recipients">
              <thead>
                <tr>
                  <th>Recipient</th>
                  <th className="hidden-sm">Event</th>
                  <th>Stage</th>
                  <th className="num hidden-sm">Attempts</th>
                  <th className="num hidden-sm">Last activity</th>
                </tr>
              </thead>
              <tbody>
                {loading
                  ? Array.from({ length: 6 }, (_, i) => (
                      <tr key={i}>
                        <td>
                          <div className="person">
                            <span className="avatar sk" />
                            <span className="cell-two">
                              <Sk w={140} />
                              <br />
                              <Sk w={180} h={11} />
                            </span>
                          </div>
                        </td>
                        <td className="hidden-sm"><Sk w={90} /></td>
                        <td><Sk w={80} h={22} /></td>
                        <td className="num hidden-sm"><Sk w={16} /></td>
                        <td className="num hidden-sm"><Sk w={70} /></td>
                      </tr>
                    ))
                  : shown.map((p) => {
                      const name = personName(p);
                      const stage = stageOf(p);
                      return (
                        <tr
                          key={p.id}
                          className="clickable"
                          aria-selected={picked === p.id}
                          tabIndex={0}
                          onClick={() => setPicked(p.id)}
                          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setPicked(p.id))}
                        >
                          <td>
                            <div className="person">
                              <Avatar name={name} />
                              <span className="cell-two" style={{ minWidth: 0 }}>
                                <b>{name}</b>
                                <span>
                                  {p.email}
                                  <span className="show-sm">{p.event_name ? ` · ${p.event_name}` : ""}</span>
                                </span>
                              </span>
                            </div>
                          </td>
                          <td className="hidden-sm muted truncate" style={{ maxWidth: 200 }}>
                            {p.event_name || <span className="dash">—</span>}
                          </td>
                          <td>
                            <StagePill stage={stage} />
                          </td>
                          <td className="num hidden-sm">{p.attempts ?? 0}</td>
                          <td className="num muted hidden-sm" style={{ whiteSpace: "nowrap" }}>{ago(lastActivity(p))}</td>
                        </tr>
                      );
                    })}
                {!loading && rows.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <div className="empty" style={{ margin: "12px 0" }}>
                        <b>{list.length === 0 ? "No recipients yet" : "No one matches"}</b>
                        <span>{list.length === 0 ? "Import a CSV or a Google Sheet to add people." : "Try another stage, event or search."}</span>
                        {list.length === 0 ? (
                          <Link className="btn btn-sm" to="/upload">
                            Import recipients
                          </Link>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}
        {rows.length > 0 ? (
          <div className="between" style={{ marginTop: 16 }}>
            <span className="meta num">
              1–{int(shown.length)} of {int(rows.length)}
            </span>
            {rows.length > shown.length ? (
              <button className="btn btn-sm" onClick={() => setLimit((l) => l + PAGE)}>
                Show {int(Math.min(PAGE, rows.length - shown.length))} more
              </button>
            ) : null}
          </div>
        ) : null}
      </section>

      {pickedPerson ? <RecipientDrawer person={pickedPerson} onClose={() => setPicked(null)} onChanged={refreshAll} /> : null}
    </>
  );
}
