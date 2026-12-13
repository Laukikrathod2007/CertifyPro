import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BlockError, Spinner, useConfirm, useToast } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { Avatar } from "../../components/Recipients";
import { TitleRow } from "../../components/Shell";
import { getJson, sendJson } from "../../lib/api";
import { int, personName, stageOf } from "../../lib/format";
import type { EmailDesign, EmailDesigns, Job, Quota, QuotaEntry } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../lib/workspace";

const JOB_KEY = "certifypro_active_job";
const DRAFT_KEY = "certifypro_email_draft";

function useJob() {
  const [job, setJob] = useState<Job | null>(null);
  const [jobId, setJobId] = useState<string | null>(() => sessionStorage.getItem(JOB_KEY));
  const timer = useRef<number | null>(null);
  const polls = useRef(0);
  const { refreshAll } = useWorkspace();

  const poll = useCallback(async (id: string) => {
    try {
      const j = await getJson<Job>(`/job/${id}`);
      setJob(j);
      if (j.done) {
        sessionStorage.removeItem(JOB_KEY);
        await refreshAll();
        return;
      }
      // Refresh the recipient list every third poll so the counts move during the run.
      polls.current += 1;
      if (polls.current % 3 === 0) void refreshAll();
      timer.current = window.setTimeout(() => void poll(id), 1500);
    } catch (e) {
      if ((e as { status?: number }).status === 404) {
        sessionStorage.removeItem(JOB_KEY);
        setJobId(null);
      } else {
        timer.current = window.setTimeout(() => void poll(id), 4000);
      }
    }
  }, [refreshAll]);

  useEffect(() => {
    if (jobId) void poll(jobId);
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [jobId, poll]);

  const start = (id: string) => {
    sessionStorage.setItem(JOB_KEY, id);
    setJob(null);
    setJobId(id);
  };
  return { job, jobId, start, running: !!jobId && (!job || !job.done) };
}

export function Send() {
  const { people, counts, health, refreshAll } = useWorkspace();
  const toast = useToast();
  const confirm = useConfirm();
  const { job, start, running } = useJob();
  const quota = useResource(() => getJson<Quota>("/email-quota"));
  const saved = (() => {
    try {
      return JSON.parse(localStorage.getItem(DRAFT_KEY) ?? "{}") as { subject?: string; body?: string };
    } catch {
      return {};
    }
  })();
  const [subject, setSubject] = useState(saved.subject ?? "Your certificate is here");
  const [body, setBody] = useState(
    saved.body ?? `Thank you for being part of the event. Your certificate is attached, and the link below lets you download it again or add it to LinkedIn.`,
  );
  const [busy, setBusy] = useState<"send" | "retry" | null>(null);

  useEffect(() => {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ subject, body }));
  }, [subject, body]);

  const list = people.data ?? [];
  const failed = list.filter((p) => stageOf(p) === "failed");
  const pending = counts.pending;
  const next = list.find((p) => stageOf(p) === "pending") ?? list[0];

  const send = async () => {
    const ok = await confirm({
      title: `Send ${int(pending)} certificates?`,
      body: (
        <>
          Each person gets the email below with their PDF attached. Sending runs on the server, so you can close this tab. Sends that fail
          can be retried.
        </>
      ),
      confirm: `Send to ${int(pending)}`,
    });
    if (!ok) return;
    setBusy("send");
    try {
      const r = await sendJson<{ job_id?: string; total?: number }>("/send-emails", "POST", { subject, message_body: body });
      if (r.job_id) {
        start(r.job_id);
        toast.ok(`Sending to ${int(r.total ?? pending)} recipients.`);
      } else {
        toast.ok("Nothing was waiting to be sent.");
      }
      await refreshAll();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const queueAll = async () => {
    const ok = await confirm({
      title: `Queue all ${int(counts.total)} recipients to be sent again?`,
      body: "Everyone goes back to waiting. Nothing is emailed until you press Send, and each person then gets a fresh PDF. Your daily sending limit still applies.",
      confirm: "Queue everyone",
    });
    if (!ok) return;
    setBusy("send");
    try {
      await sendJson("/reset-status", "POST");
      toast.ok("Everyone is queued. Press Send to email them.");
      await refreshAll();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const retry = async () => {
    const ok = await confirm({
      title: `Retry ${int(failed.length)} failed sends?`,
      body: `The page waits while they go out, about 2 seconds each, so roughly ${Math.max(1, Math.round(failed.length * 2))} seconds.`,
      confirm: "Retry now",
    });
    if (!ok) return;
    setBusy("retry");
    try {
      const r = await sendJson<{ summary: { resent_successfully: number; still_failed: number } }>("/retry-failed", "POST", { subject, message_body: body });
      const s = r.summary;
      if (s.still_failed) toast.err(`${int(s.resent_successfully)} sent, ${int(s.still_failed)} still failing.`);
      else toast.ok(`All ${int(s.resent_successfully)} sent.`);
      await refreshAll();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const sub = running
    ? "Sending now. You can leave this page; the run continues on the server."
    : pending
      ? `${int(pending)} ${pending === 1 ? "recipient is" : "recipients are"} waiting. Each gets their PDF and a personal claim link.`
      : counts.total
        ? "Everyone has been sent their certificate."
        : "No recipients yet. Import a list first.";

  return (
    <>
      <TitleRow
        title="Send certificates"
        sub={sub}
        actions={
          pending && !running ? (
            <button className="btn btn-primary" onClick={send} disabled={busy !== null || !subject.trim()}>
              {busy === "send" ? <Spinner /> : <Icon name="send" />} Send to {int(pending)}
            </button>
          ) : counts.total === 0 ? (
            <Link className="btn btn-primary" to="/upload">
              Import recipients
            </Link>
          ) : null
        }
      />

      {health.data && !health.data.credentials_ok ? (
        <p className="form-note" style={{ marginBottom: 16 }}>
          Gmail sending isn't configured (SENDER_EMAIL and APP_PASSWORD). If Brevo or Resend keys are set on the server, sending still works
          through them; otherwise sends will fail.
        </p>
      ) : null}

      <div className="work">
        <div className="stack" style={{ minWidth: 0 }}>
          {job || running ? <RunPanel job={job} /> : null}

          {!running && pending === 0 && counts.total > 0 ? (
            <section className="panel" aria-labelledby="again-title">
              <header>
                <h2 id="again-title">Send again</h2>
              </header>
              <p className="muted" style={{ marginBottom: 14 }}>
                Everyone already has their certificate. To email someone again, open them in Recipients and choose Send again, or queue
                everyone below. Each person gets a fresh PDF.
              </p>
              <div className="row" style={{ flexWrap: "wrap" }}>
                <Link className="btn" to="/participants">
                  Choose people
                </Link>
                <button className="btn" onClick={queueAll} disabled={busy !== null}>
                  <Icon name="refresh" /> Queue everyone again
                </button>
              </div>
            </section>
          ) : null}

          <section className="panel" aria-labelledby="compose-title">
            <header>
              <h2 id="compose-title">Email</h2>
              <span className="meta">Saved on this device as you type</span>
            </header>
            <div className="field">
              <label htmlFor="subj">Subject</label>
              <input id="subj" className="input" maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="msg">Message</label>
              <textarea id="msg" className="textarea" maxLength={10000} value={body} onChange={(e) => setBody(e.target.value)} />
              <span className="hint">“Dear name,” is added above it; the attachment note and claim link are added below.</span>
            </div>
          </section>

          <EmailDesigner subject={subject} body={body} name={next ? personName(next) : undefined} />
        </div>

        <aside className="work-side" aria-label="Delivery">
          <section className="panel" aria-labelledby="failed-title">
            <header>
              <h2 id="failed-title">Failed sends</h2>
              <span className={`meta num${failed.length ? " bad" : ""}`}>{int(failed.length)}</span>
            </header>
            {failed.length === 0 ? (
              <p className="muted">Nothing to retry.</p>
            ) : (
              <>
                <ul className="rail-list">
                  {failed.slice(0, 5).map((p) => (
                    <li key={p.id} className="rail-row" style={{ cursor: "default" }}>
                      <Avatar name={personName(p)} />
                      <span className="cell-two" style={{ minWidth: 0 }}>
                        <b>{personName(p)}</b>
                        <span title={p.error_message ?? undefined}>{p.email}</span>
                      </span>
                    </li>
                  ))}
                </ul>
                {failed.length > 5 ? (
                  <Link className="card-link" to="/participants?stage=failed" style={{ marginTop: 8 }}>
                    All {int(failed.length)} failed <Icon name="chevron" />
                  </Link>
                ) : null}
                <button className="btn btn-sm" style={{ marginTop: 12, display: "flex" }} onClick={retry} disabled={busy !== null || running}>
                  {busy === "retry" ? <Spinner /> : <Icon name="refresh" />} Retry {int(failed.length)} failed
                </button>
              </>
            )}
          </section>

          <section className="panel" aria-labelledby="quota-title">
            <header>
              <h2 id="quota-title">Daily sending limit</h2>
              <button className="btn btn-ghost btn-icon btn-sm" onClick={() => void quota.reload()} aria-label="Refresh limits">
                <Icon name="refresh" />
              </button>
            </header>
            {quota.error ? (
              <BlockError message="Couldn't read provider limits." onRetry={quota.reload} />
            ) : (
              <QuotaList quota={quota.data} pending={pending} />
            )}
          </section>
        </aside>
      </div>
    </>
  );
}

function RunPanel({ job }: { job: Job | null }) {
  const total = job?.total ?? 0;
  const doneCount = (job?.sent ?? 0) + (job?.failed ?? 0) + (job?.skipped ?? 0);
  const ratio = total ? Math.min(1, doneCount / total) : 0;
  const state = !job ? "Starting" : job.status === "completed" ? "Finished" : job.status === "failed" ? "Stopped" : job.status === "queued" ? "Queued" : "Sending";
  return (
    <section className="panel" aria-labelledby="run-title" aria-live="polite">
      <header>
        <h2 id="run-title">{state}</h2>
        <span className="meta num">{job ? `${int(doneCount)} of ${int(total)}` : ""}</span>
      </header>
      <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={doneCount}>
        <i style={{ width: `${ratio * 100}%` }} />
      </div>
      <div className="run-figures">
        <span>
          <b className="num">{int(job?.sent ?? 0)}</b> sent
        </span>
        <span>
          <b className={`num${job?.failed ? " bad" : ""}`}>{int(job?.failed ?? 0)}</b> failed
        </span>
        <span>
          <b className="num">{int(job?.skipped ?? 0)}</b> skipped
        </span>
      </div>
      {job?.last_error ? <div className="form-error">Last error: {job.last_error}</div> : null}
    </section>
  );
}

function isEntry(v: unknown): v is QuotaEntry {
  return !!v && typeof v === "object" && "used" in v && "limit" in v;
}

function QuotaList({ quota, pending }: { quota: Quota | null; pending: number }) {
  if (!quota) return <p className="muted">Loading…</p>;
  const entries = Object.entries(quota).filter(([, v]) => isEntry(v)) as [string, QuotaEntry][];
  if (entries.length === 0) return <p className="muted">No provider limits reported.</p>;
  const total = entries.find(([k]) => k === "total");
  const providers = entries.filter(([k]) => k !== "total");
  return (
    <div className="stack">
      {providers.map(([k, v]) => (
        <div key={k}>
          <div className="between small">
            <span style={{ textTransform: "capitalize" }}>{k}</span>
            <span className="num muted">
              {int(v.used)} of {int(v.limit)} used
            </span>
          </div>
          <div className="progress" style={{ height: 6, marginTop: 6 }} aria-hidden="true">
            <i style={{ width: `${v.limit ? Math.min(100, (v.used / v.limit) * 100) : 0}%`, background: "var(--muted)" }} />
          </div>
        </div>
      ))}
      {total ? (
        <p className="small muted">
          <b className="ink num" style={{ fontWeight: 500 }}>{int(total[1].remaining)}</b> emails left today
          {pending > total[1].remaining ? <span className="bad">, fewer than the {int(pending)} waiting</span> : null}.
        </p>
      ) : null}
    </div>
  );
}

/** Choose one of the email designs and see the real email, rendered by the server. */
function EmailDesigner({ subject, body, name }: { subject: string; body: string; name?: string }) {
  const toast = useToast();
  const designs = useResource(() => getJson<EmailDesigns>("/email-templates"));
  const [picked, setPicked] = useState<string | null>(null);
  const [html, setHtml] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const selected = picked ?? designs.data?.selected ?? null;

  useEffect(() => {
    if (!selected) return;
    let live = true;
    const t = window.setTimeout(async () => {
      try {
        const r = await sendJson<{ html: string }>("/email-preview", "POST", { template: selected, subject, message_body: body, name });
        if (live) {
          setHtml(forPreview(r.html));
          setFailed(false);
        }
      } catch {
        if (live) setFailed(true);
      }
    }, 350);
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [selected, subject, body, name]);

  const choose = async (d: EmailDesign) => {
    if (d.id === selected) return;
    const before = selected;
    setPicked(d.id);
    try {
      await sendJson("/email-template", "PUT", { template: d.id });
      toast.ok(`${d.name} will be used for every certificate email.`);
    } catch (e) {
      setPicked(before);
      toast.err(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <section className="panel" aria-labelledby="email-preview-title">
      <header>
        <h2 id="email-preview-title">Email design</h2>
        <span className="meta">{name ? `Previewed for ${name}` : "Previewed with a sample name"}</span>
      </header>
      {designs.error ? (
        <BlockError message="Couldn't load the email designs." onRetry={designs.reload} />
      ) : (
        <>
          <div className="etpl-grid" role="group" aria-label="Email design">
            {(designs.data?.templates ?? []).map((d) => (
              <button key={d.id} type="button" className="etpl" aria-pressed={d.id === selected} onClick={() => void choose(d)}>
                <span className="etpl-sw" style={{ background: d.swatch.ground }} aria-hidden="true">
                  <span className="etpl-card" style={{ background: d.swatch.card, borderTopColor: d.swatch.accent ?? "transparent" }}>
                    <i style={{ background: d.swatch.ink, width: "62%" }} />
                    <i style={{ background: d.swatch.muted, width: "88%", height: 3 }} />
                    <i style={{ background: d.swatch.muted, width: "70%", height: 3 }} />
                    <i className="etpl-btn" style={{ background: d.swatch.button }} />
                  </span>
                </span>
                <b>{d.name}</b>
                <span className="etpl-desc">{d.description}</span>
              </button>
            ))}
          </div>
          <div className="mail-frame">
            {failed ? (
              <p className="muted" style={{ padding: 20 }}>Couldn't render the preview. The email will still send.</p>
            ) : html ? (
              <iframe title="Email preview" srcDoc={html} sandbox="" />
            ) : (
              <p className="muted" style={{ padding: 20 }}>Loading…</p>
            )}
          </div>
          <p className="hint" style={{ marginTop: 10 }}>
            This is the email as it is sent, with the logo, message and claim button. The design applies to your whole organization.
          </p>
        </>
      )}
    </section>
  );
}

/**
 * Show the server's email inside the page. The real email links its logo on the public
 * address, which the page's own security policy blocks, so the preview loads the same file
 * from this server. The viewport tag is for phones opening the email; inside a frame it
 * would make the email lay out wider than the frame.
 */
function forPreview(html: string): string {
  return html
    .replace(/<meta[^>]*name="viewport"[^>]*>/i, "")
    .replace(/https?:\/\/[^"'\s)]+(\/landing\/assets\/img\/)/g, "$1");
}
