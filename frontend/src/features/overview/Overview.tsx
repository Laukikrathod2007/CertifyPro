import { useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { CertificateCanvas, nodesFromLayout, useTemplateImage } from "../../components/Certificate";
import { BlockError, Sk } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { Avatar, Facade, FacadeLegend, RecipientDrawer } from "../../components/Recipients";
import { TitleRow } from "../../components/Shell";
import { useAuth } from "../../auth/AuthContext";
import { getJson } from "../../lib/api";
import { ago, int, parseUtc, pct, personName, share, stageOf } from "../../lib/format";
import type { Layout, Participant } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../lib/workspace";

export function Overview() {
  const { people, analytics, health, counts, refreshAll } = useWorkspace();
  const { org } = useAuth();
  const [picked, setPicked] = useState<Participant | null>(null);
  const tpl = useTemplateImage();
  // The organization's own template decides this; /health only knows the shared default.
  const hasDesign = tpl.state === "ready" || (tpl.state === "loading" && !!health.data?.template_set);
  const list = people.data ?? [];
  const loading = people.loading && !people.data;

  const reachedOrBeyond = list.filter((p) => p.status === "sent" || p.status === "dispatched_to_backup").length;
  const opened = list.filter((p) => p.email_opened_at).length;
  const claimed = list.filter((p) => p.claimed_at).length;

  const failed = list.filter((p) => stageOf(p) === "failed");
  const recentClaims = useMemo(
    () =>
      list
        .filter((p) => p.claimed_at)
        .sort((a, b) => (parseUtc(b.claimed_at)?.getTime() ?? 0) - (parseUtc(a.claimed_at)?.getTime() ?? 0))
        .slice(0, 5),
    [list],
  );

  const finding = (() => {
    if (loading) return null;
    if (counts.total === 0) return "No recipients yet. Choose a design, then import your attendee list.";
    const parts: string[] = [];
    if (counts.failed) parts.push(`${counts.failed} ${counts.failed === 1 ? "send" : "sends"} failed`);
    if (counts.pending) parts.push(`${counts.pending} ${counts.pending === 1 ? "certificate hasn't" : "certificates haven't"} gone out yet`);
    if (parts.length) return `${parts.join(" and ")}. ${int(claimed)} of ${int(counts.total)} claimed so far.`;
    return `Every certificate has gone out. ${int(claimed)} of ${int(counts.total)} recipients have claimed theirs.`;
  })();

  const primary = (() => {
    if (loading) return null;
    if (tpl.state === "missing")
      return (
        <Link className="btn btn-primary" to="/editor">
          Choose a design
        </Link>
      );
    if (counts.total === 0)
      return (
        <Link className="btn btn-primary" to="/upload">
          <Icon name="import" /> Import recipients
        </Link>
      );
    if (counts.pending)
      return (
        <Link className="btn btn-primary" to="/email-queue">
          <Icon name="send" /> Send {int(counts.pending)} certificates
        </Link>
      );
    if (counts.failed)
      return (
        <Link className="btn btn-primary" to="/email-queue">
          <Icon name="refresh" /> Retry {int(counts.failed)} failed
        </Link>
      );
    return (
      <Link className="btn" to="/upload">
        <Icon name="import" /> Import another list
      </Link>
    );
  })();

  return (
    <>
      <TitleRow
        title={org?.name ? `${org.name}` : "Overview"}
        sub={finding ?? <Sk w={360} h={16} />}
        actions={
          <>
            {people.updatedAt ? (
              <span className="stamp">
                Updated {new Date(people.updatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </span>
            ) : null}
            <button className="btn btn-ghost btn-icon" onClick={() => void refreshAll()} aria-label="Refresh" title="Refresh">
              <Icon name="refresh" />
            </button>
            {primary}
          </>
        }
      />

      {counts.total === 0 && !loading && !people.error ? (
        <FirstRun templateSet={hasDesign} emailReady={!!health.data?.credentials_ok} />
      ) : (
        <div className="overview-grid">
          <div className="stack" style={{ minWidth: 0 }}>
            <section className="kpis" style={{ ["--n" as string]: 4 }} aria-label="Batch totals">
              <Kpi label="Recipients" value={loading ? null : int(counts.total)} note={loading ? null : `${int(counts.pending)} not sent yet`} />
              <Kpi
                label="Delivered"
                value={loading ? null : int(reachedOrBeyond)}
                note={loading ? null : counts.failed ? <span className="bad">{int(counts.failed)} failed</span> : "No failed sends"}
              />
              <Kpi label="Opened" value={loading ? null : pct(share(opened, reachedOrBeyond))} note={loading ? null : `${int(opened)} of ${int(reachedOrBeyond)} delivered`} />
              <Kpi label="Claimed" value={loading ? null : pct(share(claimed, reachedOrBeyond))} note={loading ? null : `${int(claimed)} of ${int(reachedOrBeyond)} delivered`} />
            </section>

            <section className="panel" aria-labelledby="facade-title">
              <header>
                <div>
                  <h2 id="facade-title">Who has their certificate</h2>
                  <p className="meta" style={{ marginTop: 2 }}>
                    One window per recipient. Lit when they claim it.
                  </p>
                </div>
                <Link className="card-link" to="/participants">
                  All recipients <Icon name="chevron" />
                </Link>
              </header>
              {people.error && !people.data ? (
                <BlockError message="Couldn't load recipients." onRetry={people.reload} />
              ) : loading ? (
                <div className="facade" aria-hidden="true">
                  {Array.from({ length: 120 }, (_, i) => (
                    <span key={i} className="win" />
                  ))}
                </div>
              ) : (
                <>
                  <Funnel total={counts.total} delivered={reachedOrBeyond} opened={opened} claimed={claimed} />
                  <div style={{ marginTop: 20 }}>
                    <Facade people={list} onPick={setPicked} />
                  </div>
                  <div style={{ marginTop: 16 }}>
                    <FacadeLegend counts={counts} />
                  </div>
                  {counts.revoked + counts.expired > 0 ? (
                    <p className="meta" style={{ marginTop: 8 }}>
                      Revoked and expired windows are counted on their own, even if the person had claimed or opened it before.
                    </p>
                  ) : null}
                </>
              )}
            </section>

            <section className="panel" aria-labelledby="events-title">
              <header className="wrap-head">
                <h2 id="events-title">By event</h2>
                <span className="meta">Opened and claimed as a share of each event's recipients</span>
              </header>
              {analytics.error && !analytics.data ? (
                <BlockError message="Couldn't load event totals." onRetry={analytics.reload} />
              ) : (
                <div className="table-wrap">
                  <table className="data">
                    <thead>
                      <tr>
                        <th>Event</th>
                        <th className="num hidden-sm">Recipients</th>
                        <th className="num hidden-sm">Delivered</th>
                        <th className="num">Opened</th>
                        <th className="num">Claimed</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(analytics.data?.by_event ?? []).length === 0 && !analytics.loading ? (
                        <tr>
                          <td colSpan={5} className="muted">
                            No events yet. Label recipients with an event to compare batches.
                          </td>
                        </tr>
                      ) : null}
                      {analytics.loading && !analytics.data
                        ? [0, 1].map((i) => (
                            <tr key={i}>
                              <td><Sk w={160} /></td>
                              <td className="num"><Sk w={30} /></td>
                              <td className="num"><Sk w={30} /></td>
                              <td className="num"><Sk w={40} /></td>
                              <td className="num"><Sk w={40} /></td>
                            </tr>
                          ))
                        : (analytics.data?.by_event ?? [])
                            .slice()
                            .sort((a, b) => b.total - a.total)
                            .map((e) => (
                              <tr key={e.event_name}>
                                <td>
                                  <span className="cell-two">
                                    <b>{e.event_name}</b>
                                    <span className="show-sm">
                                      {int(e.total)} recipients · {int(e.sent)} delivered
                                    </span>
                                  </span>
                                </td>
                                <td className="num hidden-sm">{int(e.total)}</td>
                                <td className="num hidden-sm">{int(e.sent)}</td>
                                <td className="num">
                                  {pct(e.open_rate)} <span className="faint hidden-sm">({int(e.opened)})</span>
                                </td>
                                <td className="num">
                                  {pct(e.claim_rate)} <span className="faint hidden-sm">({int(e.claimed)})</span>
                                </td>
                              </tr>
                            ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>

          <aside className="rail" aria-label="Activity">
            <div>
              <h2 className="rail-title">Needs attention</h2>
              <div className="panel">
                {failed.length === 0 ? (
                  <p className="muted">
                    {counts.pending ? `Nothing failed. ${int(counts.pending)} still waiting to be sent.` : "Nothing failed. No sends are waiting."}
                  </p>
                ) : (
                  <>
                    <ul className="rail-list">
                      {failed.slice(0, 4).map((p) => (
                        <li key={p.id}>
                          <button className="rail-row" onClick={() => setPicked(p)}>
                            <Avatar name={personName(p)} />
                            <span className="cell-two" style={{ minWidth: 0 }}>
                              <b>{personName(p)}</b>
                              <span className="bad">{p.error_message ? shortError(p.error_message) : "Send failed"}</span>
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                    <Link className="btn btn-sm" style={{ marginTop: 12 }} to="/email-queue">
                      Retry {int(failed.length)} failed
                    </Link>
                  </>
                )}
              </div>
            </div>

            <div>
              <h2 className="rail-title">Recent claims</h2>
              <div className="panel">
                {recentClaims.length === 0 ? (
                  <p className="muted">No one has claimed a certificate yet. Claims appear here as recipients open their link.</p>
                ) : (
                  <ul className="rail-list">
                    {recentClaims.map((p) => (
                      <li key={p.id}>
                        <button className="rail-row" onClick={() => setPicked(p)}>
                          <Avatar name={personName(p)} />
                          <span className="cell-two" style={{ minWidth: 0, flex: 1 }}>
                            <b>{personName(p)}</b>
                            <span>{p.event_name || p.email}</span>
                          </span>
                          <span className="meta" style={{ whiteSpace: "nowrap" }}>{ago(p.claimed_at)}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <Link className="btn btn-sm" style={{ marginTop: 12 }} to="/certificates">
                  View all certificates
                </Link>
              </div>
            </div>

            <div>
              <h2 className="rail-title">Current design</h2>
              <DesignCard tpl={tpl} sample={list.find((p) => stageOf(p) === "pending") ?? list[0]} />
            </div>
          </aside>
        </div>
      )}

      {picked ? (
        <RecipientDrawer
          person={list.find((p) => p.id === picked.id) ?? picked}
          onClose={() => setPicked(null)}
          onChanged={refreshAll}
        />
      ) : null}
    </>
  );
}

function shortError(msg: string): string {
  const m = msg.replace(/\s+/g, " ").trim();
  return m.length > 60 ? `${m.slice(0, 57)}…` : m;
}

function Kpi({ label, value, note }: { label: string; value: string | null; note: ReactNode }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value ?? <Sk w={64} h={24} />}</div>
      <div className="kpi-note">{note ?? <Sk w={100} h={12} />}</div>
    </div>
  );
}

/** Imported → delivered → opened → claimed, one amber at three intensities on one track. */
function Funnel({ total, delivered, opened, claimed }: { total: number; delivered: number; opened: number; claimed: number }) {
  const w = (n: number) => `${total ? (n / total) * 100 : 0}%`;
  return (
    <div>
      <div className="funnel" role="img" aria-label={`${claimed} claimed, ${opened - claimed} opened but not claimed, ${delivered - opened} delivered and unopened, of ${total}`}>
        <i style={{ width: w(claimed), background: "var(--accent)" }} />
        <i style={{ width: w(opened - claimed), background: "var(--accent-dim)" }} />
        <i style={{ width: w(delivered - opened), background: "var(--window-sent)" }} />
      </div>
      <div className="progress-ends">
        <span>
          <b className="ink" style={{ fontWeight: 500 }}>{int(claimed)}</b> claimed
        </span>
        <span>{int(total)} recipients</span>
      </div>
    </div>
  );
}

function DesignCard({ sample, tpl }: { sample?: Participant; tpl: ReturnType<typeof useTemplateImage> }) {
  const layout = useResource(() => getJson<Layout>("/layout"));
  const name = sample ? personName(sample) : "Recipient Name";
  return (
    <div className="panel">
      {tpl.state === "missing" ? (
        <div className="empty">
          <b>No design yet</b>
          <span>Pick a built-in template or upload your own.</span>
          <Link className="btn btn-sm" to="/editor">Choose a design</Link>
        </div>
      ) : tpl.state === "error" ? (
        <BlockError message="Couldn't load the template." onRetry={tpl.reload} />
      ) : (
        <>
          {layout.data && tpl.url ? (
            <CertificateCanvas
              imageUrl={tpl.url}
              aspect={tpl.size ? tpl.size.w / tpl.size.h : 1920 / 1357}
              nodes={nodesFromLayout(layout.data, name)}
              label={`Certificate preview for ${name}`}
            />
          ) : (
            <div className="cert-frame" style={{ background: "var(--raised)" }} />
          )}
          <div className="between" style={{ marginTop: 12 }}>
            <span className="meta truncate">Shown with {sample ? "the next recipient" : "a sample name"}</span>
            <Link className="card-link" to="/editor">
              Edit design <Icon name="chevron" />
            </Link>
          </div>
        </>
      )}
    </div>
  );
}

function FirstRun({ templateSet, emailReady }: { templateSet: boolean; emailReady: boolean }) {
  const steps = [
    { done: templateSet, title: "Choose a design", body: "Start from one of six built-in certificates or upload your own PNG.", to: "/editor", cta: "Open the studio" },
    { done: false, title: "Import your attendees", body: "Upload a CSV with a name and an email column. You'll see a dry run before anything is saved.", to: "/upload", cta: "Import a CSV" },
    { done: emailReady, title: "Connect email sending", body: "Set SENDER_EMAIL and APP_PASSWORD, or a Brevo or Resend key, on the server.", to: "/settings", cta: "See sending settings" },
    { done: false, title: "Send the batch", body: "Every person gets their PDF and a claim link. Progress shows live.", to: "/email-queue", cta: "Go to Send" },
  ];
  const doneCount = steps.filter((s) => s.done).length;
  return (
    <section className="panel" aria-labelledby="setup-title" style={{ maxWidth: 880 }}>
      <header>
        <h2 id="setup-title">Set up your first batch</h2>
        <span className="meta num">
          {doneCount} of {steps.length} done
        </span>
      </header>
      <div className="progress" aria-hidden="true">
        <i style={{ width: `${(doneCount / steps.length) * 100}%` }} />
      </div>
      <ol className="setup-list">
        {steps.map((s) => (
          <li key={s.title} data-done={s.done || undefined}>
            <span className="setup-check" aria-hidden="true">{s.done ? <Icon name="check" /> : null}</span>
            <div style={{ flex: 1, minWidth: 0 }}>
              <b>{s.title}</b>
              <p className="muted">{s.body}</p>
            </div>
            {s.done ? <span className="pill positive">Done</span> : <Link className="btn btn-sm" to={s.to}>{s.cta}</Link>}
          </li>
        ))}
      </ol>
    </section>
  );
}
