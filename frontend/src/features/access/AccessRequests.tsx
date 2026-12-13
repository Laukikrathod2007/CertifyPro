import { useMemo, useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext";
import { BlockError, Drawer, Sk, Spinner, useConfirm, useToast } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { Avatar } from "../../components/Recipients";
import { TitleRow } from "../../components/Shell";
import { getJson, sendJson } from "../../lib/api";
import { ago, date, dateTime, int } from "../../lib/format";
import type { AccessRequest, AccessRequestList, AccessStatus } from "../../lib/types";
import { useResource } from "../../lib/useResource";

const statusLabel: Record<AccessStatus, string> = {
  pending: "New",
  approved: "Invited",
  declined: "Declined",
  registered: "Joined",
};
const statusTone: Record<AccessStatus, string> = { pending: "lit", approved: "", declined: "negative", registered: "positive" };
const volumeLabel: Record<string, string> = { under_500: "Under 500 a year", "500_5000": "500 to 5,000 a year", over_5000: "Over 5,000 a year" };
const useLabel: Record<string, string> = { events: "Events and courses", training: "Company training", other: "Something else" };

const filters: { id: AccessStatus | "all"; label: string }[] = [
  { id: "pending", label: "New" },
  { id: "approved", label: "Invited" },
  { id: "registered", label: "Joined" },
  { id: "declined", label: "Declined" },
  { id: "all", label: "All" },
];

export function AccessRequests() {
  const { user } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const [filter, setFilter] = useState<AccessStatus | "all">("pending");
  const [pickedId, setPickedId] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const data = useResource(() => getJson<AccessRequestList>("/api/admin/access-requests"));

  const all = data.data?.requests ?? [];
  const counts = data.data?.counts;
  const rows = useMemo(() => (filter === "all" ? all : all.filter((r) => r.status === filter)), [all, filter]);
  const picked = all.find((r) => r.id === pickedId) ?? null;
  const loading = data.loading && !data.data;

  if (user && user.is_admin === false) return <Navigate to="/dashboard" replace />;

  const countFor = (id: AccessStatus | "all") => (!counts ? 0 : id === "all" ? Object.values(counts).reduce((a, b) => a + b, 0) : counts[id] ?? 0);

  const approve = async (r: AccessRequest) => {
    const reissue = r.status === "approved";
    const ok = await confirm({
      title: reissue ? `Send ${r.name} a new invite?` : `Approve ${r.name}?`,
      body: (
        <>
          {reissue ? "The earlier link stops working. " : ""}We email <b>{r.email}</b> a personal link to create their account. It works once and
          expires in 7 days.
        </>
      ),
      confirm: reissue ? "Send new invite" : "Approve and send invite",
    });
    if (!ok) return;
    setBusy(r.id);
    try {
      const res = await sendJson<{ invite_url: string }>(`/api/admin/access-requests/${r.id}/approve`, "POST");
      try {
        await navigator.clipboard.writeText(res.invite_url);
        toast.ok(`Invite emailed to ${r.email}. The link is also copied.`);
      } catch {
        toast.ok(`Invite emailed to ${r.email}.`);
      }
      await data.reload();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const decline = async (r: AccessRequest) => {
    const ok = await confirm({
      title: `Decline ${r.name}?`,
      body: `${r.name} gets a short, polite email saying you can't offer an account right now. You can still approve them later.`,
      confirm: "Decline and notify",
      danger: true,
    });
    if (!ok) return;
    setBusy(r.id);
    try {
      await sendJson(`/api/admin/access-requests/${r.id}/decline`, "POST", { send_email: true });
      toast.ok(`${r.name} was declined.`);
      await data.reload();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <TitleRow
        title="Access requests"
        sub={
          counts
            ? counts.pending
              ? `${int(counts.pending)} ${counts.pending === 1 ? "person is" : "people are"} waiting for a decision.`
              : "Nobody is waiting. New requests from the website appear here."
            : "People who asked for an account on the website."
        }
      />

      <div className="counts" style={{ ["--n" as string]: filters.length }} role="group" aria-label="Filter requests">
        {filters.map((f) => (
          <button key={f.id} className="count-card" aria-pressed={filter === f.id} onClick={() => setFilter(f.id)}>
            <span>{f.label}</span>
            <b>{loading ? "—" : int(countFor(f.id))}</b>
          </button>
        ))}
      </div>

      <section className="panel" aria-labelledby="req-title">
        <header>
          <h2 id="req-title">
            {filters.find((f) => f.id === filter)?.label} <span className="faint num" style={{ fontWeight: 400 }}>{int(rows.length)}</span>
          </h2>
          <button className="btn btn-ghost btn-icon btn-sm" onClick={() => void data.reload()} aria-label="Refresh requests">
            <Icon name="refresh" />
          </button>
        </header>

        {data.error && !data.data ? (
          <BlockError message="Couldn't load access requests." onRetry={data.reload} updatedAt={data.updatedAt} />
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Person</th>
                  <th className="hidden-sm">Organization</th>
                  <th className="hidden-sm">Issuing</th>
                  <th>Status</th>
                  <th className="num">Asked</th>
                </tr>
              </thead>
              <tbody>
                {loading
                  ? Array.from({ length: 4 }, (_, i) => (
                      <tr key={i}>
                        <td><Sk w={150} /></td>
                        <td className="hidden-sm"><Sk w={110} /></td>
                        <td className="hidden-sm"><Sk w={90} /></td>
                        <td><Sk w={70} h={22} /></td>
                        <td className="num"><Sk w={50} /></td>
                      </tr>
                    ))
                  : rows.map((r) => (
                      <tr
                        key={r.id}
                        className="clickable"
                        aria-selected={pickedId === r.id}
                        tabIndex={0}
                        onClick={() => setPickedId(r.id)}
                        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setPickedId(r.id))}
                      >
                        <td>
                          <div className="person">
                            <Avatar name={r.name} />
                            <span className="cell-two" style={{ minWidth: 0 }}>
                              <b>{r.name}</b>
                              <span>
                                {r.email}
                                <span className="show-sm"> · {r.organization}</span>
                              </span>
                            </span>
                          </div>
                        </td>
                        <td className="hidden-sm truncate" style={{ maxWidth: 220 }}>
                          {r.organization}
                          {r.role ? <span className="faint"> · {r.role}</span> : null}
                        </td>
                        <td className="hidden-sm muted">{r.use_case ? useLabel[r.use_case] : <span className="dash">—</span>}</td>
                        <td>
                          <span className={`pill ${statusTone[r.status]}`}>
                            {r.status === "approved" && r.invite_state === "expired" ? "Invite expired" : statusLabel[r.status]}
                          </span>
                        </td>
                        <td className="num muted" style={{ whiteSpace: "nowrap" }}>{ago(r.created_at)}</td>
                      </tr>
                    ))}
                {!loading && rows.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <div className="empty" style={{ margin: "12px 0" }}>
                        <b>{all.length === 0 ? "No requests yet" : "Nothing here"}</b>
                        <span>
                          {all.length === 0
                            ? "When someone fills in Request access on the website, they show up here and you get an email."
                            : "Try another filter."}
                        </span>
                      </div>
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {picked ? (
        <Drawer title="Access request" onClose={() => setPickedId(null)}>
          <div className="person" style={{ marginBottom: 16 }}>
            <Avatar name={picked.name} size={44} />
            <div className="cell-two" style={{ minWidth: 0 }}>
              <b style={{ fontSize: 16 }}>{picked.name}</b>
              <span>{picked.email}</span>
            </div>
          </div>
          <div className="row" style={{ marginBottom: 20, flexWrap: "wrap" }}>
            <span className={`pill ${statusTone[picked.status]}`}>{statusLabel[picked.status]}</span>
            {picked.status === "approved" ? (
              <span className="pill plain">{picked.invite_state === "expired" ? "Invite expired" : `Invite valid until ${date(picked.invite_expires_at)}`}</span>
            ) : null}
          </div>

          <dl className="kv">
            <dt>Organization</dt>
            <dd>{picked.organization}</dd>
            <dt>Role</dt>
            <dd>{picked.role || <span className="dash">—</span>}</dd>
            <dt>Issuing for</dt>
            <dd>{picked.use_case ? useLabel[picked.use_case] : <span className="dash">—</span>}</dd>
            <dt>Volume</dt>
            <dd>{picked.volume ? volumeLabel[picked.volume] : <span className="dash">—</span>}</dd>
            <dt>Asked</dt>
            <dd>{dateTime(picked.created_at)} ({ago(picked.created_at)})</dd>
            {picked.decided_at ? (
              <>
                <dt>Decided</dt>
                <dd>{dateTime(picked.decided_at)}</dd>
              </>
            ) : null}
            {picked.registered_at ? (
              <>
                <dt>Joined</dt>
                <dd>{dateTime(picked.registered_at)}</dd>
              </>
            ) : null}
          </dl>

          {picked.message ? (
            <div style={{ marginTop: 20 }}>
              <div className="label" style={{ marginBottom: 8 }}>Their message</div>
              <p style={{ whiteSpace: "pre-line", lineHeight: "22px" }}>{picked.message}</p>
            </div>
          ) : null}

          {picked.status !== "registered" ? (
            <div className="row" style={{ marginTop: 28, paddingTop: 20, borderTop: "1px solid var(--rule)", flexWrap: "wrap" }}>
              <button className="btn btn-primary" disabled={busy === picked.id} onClick={() => void approve(picked)}>
                {busy === picked.id ? <Spinner /> : <Icon name="send" />}{" "}
                {picked.status === "approved" ? "Send a new invite" : picked.status === "declined" ? "Approve after all" : "Approve and send invite"}
              </button>
              {picked.status !== "declined" ? (
                <button className="btn btn-danger" disabled={busy === picked.id} onClick={() => void decline(picked)}>
                  Decline
                </button>
              ) : null}
            </div>
          ) : (
            <p className="muted" style={{ marginTop: 24, fontSize: 13 }}>
              This person created their account, so there is nothing left to do.
            </p>
          )}
        </Drawer>
      ) : null}
    </>
  );
}
