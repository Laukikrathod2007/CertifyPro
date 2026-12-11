import { useState, type FormEvent } from "react";
import { BlockError, Sk, Spinner, useConfirm, useToast } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { Avatar, RecipientDrawer } from "../../components/Recipients";
import { TitleRow } from "../../components/Shell";
import { downloadBlob, getJson, sendJson } from "../../lib/api";
import { date, int, isExpired, personName } from "../../lib/format";
import type { Participant } from "../../lib/types";
import { useWorkspace } from "../../lib/workspace";

interface VerifyResult {
  valid: boolean;
  status: string;
  status_label: string;
  recipient: { name: string; display_name: string };
  credential: { event_name: string | null; issued_at: string | null; expires_at: string | null; is_revoked: boolean; is_expired: boolean };
  issuer: { name: string; website: string | null };
  links: { verify_url: string };
}

type Validity = "valid" | "revoked" | "expired";
const validity = (p: Participant): Validity => (p.is_revoked ? "revoked" : isExpired(p) ? "expired" : "valid");

export function Certificates() {
  const { people, refreshAll } = useWorkspace();
  const toast = useToast();
  const confirm = useConfirm();
  const [busy, setBusy] = useState<string | null>(null);
  const [view, setView] = useState<Validity | "all">("all");
  const [picked, setPicked] = useState<number | null>(null);
  const [shownCount, setShownCount] = useState(25);
  const list = people.data ?? [];
  const loading = people.loading && !people.data;

  const issued = list.filter((p) => p.certificate_file);
  const notRendered = list.filter((p) => !p.certificate_file && p.status === "pending").length;
  const counts = { valid: 0, revoked: 0, expired: 0 };
  for (const p of issued) counts[validity(p)] += 1;
  const rows = (view === "all" ? issued : issued.filter((p) => validity(p) === view)).slice(0, shownCount);

  const zip = async () => {
    setBusy("zip");
    try {
      await downloadBlob("/download-certificates", "certificates.zip");
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const generate = async () => {
    const ok = await confirm({
      title: `Render ${int(notRendered)} PDFs now?`,
      body: "Certificates are rendered automatically when you send. Render them now if you want to download or hand them out first.",
      confirm: `Render ${int(notRendered)}`,
    });
    if (!ok) return;
    setBusy("gen");
    try {
      const r = await sendJson<{ summary: { generated: number; failed: number } }>("/generate-pending", "POST");
      if (r.summary.failed) toast.err(`${int(r.summary.generated)} rendered, ${int(r.summary.failed)} failed.`);
      else toast.ok(`${int(r.summary.generated)} PDFs rendered.`);
      await refreshAll();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const toggleRevoke = async (p: Participant) => {
    const name = personName(p);
    if (!p.is_revoked) {
      const ok = await confirm({
        title: `Revoke ${name}'s certificate?`,
        body: "Anyone who scans its QR code will see it as revoked. You can restore it later.",
        confirm: "Revoke",
        danger: true,
      });
      if (!ok) return;
    }
    setBusy(`r${p.id}`);
    try {
      await sendJson(`/participants/${p.id}/${p.is_revoked ? "restore" : "revoke"}`, "POST");
      toast.ok(p.is_revoked ? `${name}'s certificate is valid again.` : `${name}'s certificate is revoked.`);
      await refreshAll();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const picks = picked != null ? list.find((p) => p.id === picked) : undefined;

  return (
    <>
      <TitleRow
        title="Certificates"
        sub={
          loading ? (
            <Sk w={300} h={16} />
          ) : (
            <>
              <b>{int(counts.valid)}</b> of {int(issued.length)} issued certificates are valid right now.
              {notRendered ? ` ${int(notRendered)} recipients don't have a PDF yet.` : ""}
            </>
          )
        }
        actions={
          <>
            {notRendered ? (
              <button className="btn" onClick={generate} disabled={busy !== null}>
                {busy === "gen" ? <Spinner /> : null} Render {int(notRendered)} PDFs
              </button>
            ) : null}
            <button className="btn btn-primary" onClick={zip} disabled={busy !== null || issued.length === 0}>
              {busy === "zip" ? <Spinner /> : <Icon name="download" />} Download all (ZIP)
            </button>
          </>
        }
      />

      <div className="work">
        <section className="panel" aria-labelledby="register-title">
          <header style={{ flexWrap: "wrap" }}>
            <h2 id="register-title">Issued</h2>
            <div className="seg" role="group" aria-label="Validity" style={{ background: "var(--sunken)" }}>
              {(["all", "valid", "revoked", "expired"] as const).map((v) => (
                <button key={v} aria-pressed={view === v} onClick={() => (setView(v), setShownCount(25))}>
                  {v === "all" ? "All" : v[0].toUpperCase() + v.slice(1)}{" "}
                  <span className="faint num">{int(v === "all" ? issued.length : counts[v])}</span>
                </button>
              ))}
            </div>
          </header>
          {people.error && !people.data ? (
            <BlockError message="Couldn't load certificates." onRetry={people.reload} />
          ) : (
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th>Recipient</th>
                    <th className="hidden-sm">Certificate ID</th>
                    <th className="num">Issued</th>
                    <th className="num hidden-sm">Expires</th>
                    <th style={{ width: 96 }}>
                      <span className="visually-hidden">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((p) => {
                    const v = validity(p);
                    const name = personName(p);
                    return (
                      <tr key={p.id} className="clickable" onClick={() => setPicked(p.id)}>
                        <td>
                          <div className="person">
                            <Avatar name={name} />
                            <span className="cell-two" style={{ minWidth: 0 }}>
                              <b>{name}</b>
                              <span>
                                {v === "valid" ? (
                                  <span className="good">Valid</span>
                                ) : v === "revoked" ? (
                                  <span className="bad">Revoked</span>
                                ) : (
                                  <span style={{ color: "var(--pill-warning-ink)" }}>Expired</span>
                                )}
                                {p.event_name ? ` · ${p.event_name}` : ""}
                              </span>
                            </span>
                          </div>
                        </td>
                        <td className="hidden-sm mono faint">{p.verify_token?.slice(0, 8)}…</td>
                        <td className="num muted">{date(p.last_sent_at ?? p.created_at)}</td>
                        <td className="num muted hidden-sm">{p.expires_at ? date(p.expires_at) : <span className="dash">—</span>}</td>
                        <td style={{ textAlign: "right" }}>
                          <button
                            className="text-action small"
                            disabled={busy === `r${p.id}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              void toggleRevoke(p);
                            }}
                          >
                            {p.is_revoked ? "Restore" : "Revoke"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                  {!loading && rows.length === 0 ? (
                    <tr>
                      <td colSpan={5}>
                        <div className="empty" style={{ margin: "12px 0" }}>
                          <b>{issued.length === 0 ? "No certificates issued yet" : `No ${view} certificates`}</b>
                          <span>{issued.length === 0 ? "PDFs appear here once they're rendered or sent." : "Choose another view."}</span>
                        </div>
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          )}
          {(() => {
            const all = view === "all" ? issued.length : counts[view];
            return all > rows.length ? (
              <div className="between" style={{ marginTop: 16 }}>
                <span className="meta num">1–{int(rows.length)} of {int(all)}</span>
                <button className="btn btn-sm" onClick={() => setShownCount((n) => n + 25)}>Show {int(Math.min(25, all - rows.length))} more</button>
              </div>
            ) : null;
          })()}
        </section>

        <aside className="work-side">
          <VerifyBox />
          <section className="panel" aria-labelledby="states-title">
            <header>
              <h2 id="states-title">What verifiers see</h2>
            </header>
            <ul className="states">
              <li>
                <span className="pill positive">Valid</span>
                <span className="muted">Name, event, issuer and date, confirmed by you.</span>
              </li>
              <li>
                <span className="pill negative">Revoked</span>
                <span className="muted">You withdrew it. The PDF still exists but no longer counts.</span>
              </li>
              <li>
                <span className="pill warning">Expired</span>
                <span className="muted">Its expiry date has passed.</span>
              </li>
              <li>
                <span className="pill">Not found</span>
                <span className="muted">No certificate has that ID: likely forged or mistyped.</span>
              </li>
            </ul>
          </section>
        </aside>
      </div>

      {picks ? <RecipientDrawer person={picks} onClose={() => setPicked(null)} onChanged={refreshAll} /> : null}
    </>
  );
}

function VerifyBox() {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<VerifyResult | "not-found" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const check = async (e: FormEvent) => {
    e.preventDefault();
    const token = value.trim().split(/[/?#]/).filter(Boolean).pop() ?? "";
    if (!token) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await getJson<VerifyResult>(`/api/v1/verify/${encodeURIComponent(token)}`, false));
    } catch (err) {
      if ((err as { status?: number }).status === 404) setResult("not-found");
      else setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel" aria-labelledby="verify-title">
      <header>
        <h2 id="verify-title">Check a certificate</h2>
      </header>
      <form onSubmit={check}>
        <label className="visually-hidden" htmlFor="verify-input">
          Verification link or certificate ID
        </label>
        <div className="joined">
          <input id="verify-input" className="input" value={value} onChange={(e) => setValue(e.target.value)} placeholder="Paste a verify link or ID" />
          <button className="btn" disabled={busy || !value.trim()}>
            {busy ? <Spinner /> : null} Check
          </button>
        </div>
      </form>
      {error ? (
        <div style={{ marginTop: 12 }}>
          <BlockError message={error} />
        </div>
      ) : null}
      {result === "not-found" ? (
        <div className="well" style={{ marginTop: 12 }}>
          <span className="pill">Not found</span>
          <p className="muted" style={{ marginTop: 8 }}>No certificate has that ID.</p>
        </div>
      ) : result ? (
        <div className="well" style={{ marginTop: 12 }}>
          <span className={`pill ${result.credential.is_revoked ? "negative" : result.credential.is_expired ? "warning" : "positive"}`}>
            {result.status_label}
          </span>
          <p style={{ marginTop: 10, fontWeight: 500 }}>{result.recipient.display_name || result.recipient.name}</p>
          <p className="muted small" style={{ marginTop: 2 }}>
            {[result.credential.event_name, result.issuer.name, result.credential.issued_at ? `issued ${date(result.credential.issued_at)}` : null]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <a className="card-link" style={{ marginTop: 10 }} href={result.links.verify_url} target="_blank" rel="noreferrer">
            Open public page <Icon name="external" />
          </a>
        </div>
      ) : null}
    </section>
  );
}
