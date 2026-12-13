import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext";
import { BlockError, Dialog, Spinner, useConfirm, useToast } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { TitleRow } from "../../components/Shell";
import { getJson, sendJson } from "../../lib/api";
import { ago, date, int } from "../../lib/format";
import type { IntegrationKey, Organization, Quota, QuotaEntry } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../lib/workspace";

type Section = "org" | "sending" | "api" | "data";
const sections: { id: Section; label: string }[] = [
  { id: "org", label: "Organization" },
  { id: "sending", label: "Email sending" },
  { id: "api", label: "API keys" },
  { id: "data", label: "Data" },
];

export function Settings() {
  const [params, setParams] = useSearchParams();
  const section = (sections.find((s) => s.id === params.get("section"))?.id ?? "org") as Section;
  return (
    <div className="settings-wrap">
      <TitleRow title="Settings" sub={sections.find((s) => s.id === section)?.label} />
      <div className="tabs" role="tablist" aria-label="Settings sections">
        {sections.map((s) => (
          <button key={s.id} role="tab" className="tab" aria-selected={section === s.id} onClick={() => setParams({ section: s.id }, { replace: true })}>
            {s.label}
          </button>
        ))}
      </div>
      {section === "org" ? <OrgSection /> : section === "sending" ? <SendingSection /> : section === "api" ? <ApiSection /> : <DataSection />}
    </div>
  );
}

function OrgSection() {
  const { org, setOrg, user } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(org?.name ?? "");
  const [slug, setSlug] = useState(org?.slug ?? "");
  const [website, setWebsite] = useState(org?.website ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dirty = name !== (org?.name ?? "") || slug !== (org?.slug ?? "") || website !== (org?.website ?? "");
  const slugOk = /^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const o = await sendJson<Organization>("/organizations/me", "PUT", { name: name.trim(), slug, website: website.trim() || null });
      setOrg({ ...org!, ...o });
      toast.ok("Organization saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="set-row">
        <div className="set-label">
          <h2>Public identity</h2>
          <p>Shown as the issuer on every verification and claim page.</p>
          <p className="summary">
            Created {date(org?.created_at)}
            <br />
            Admin: {user?.email}
          </p>
        </div>
        <form className="set-panel" onSubmit={save}>
          <div className="field">
            <label htmlFor="o-name">Organization name</label>
            <input id="o-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="o-slug">Short name</label>
            <input id="o-slug" className="input" value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} aria-invalid={!slugOk} aria-describedby="slug-hint" />
            <span id="slug-hint" className={`hint${slugOk ? "" : " bad"}`}>
              {slugOk ? `Used in your public address: certifypro / ${slug}` : "Lowercase letters, numbers and single hyphens only."}
            </span>
          </div>
          <div className="field">
            <label htmlFor="o-site">Website</label>
            <input id="o-site" className="input" type="url" value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://" />
          </div>
          {error ? <div className="form-error">{error}</div> : null}
          <div className="panel-foot">
            <button className="btn btn-primary" disabled={!dirty || !slugOk || !name.trim() || busy}>
              {busy ? <Spinner /> : null} Save
            </button>
          </div>
        </form>
      </div>
    </>
  );
}

function SendingSection() {
  const { health } = useWorkspace();
  const quota = useResource(() => getJson<Quota>("/email-quota"));
  const entries = quota.data ? (Object.entries(quota.data).filter(([, v]) => v && typeof v === "object" && "limit" in (v as object)) as [string, QuotaEntry][]) : [];
  return (
    <>
      <div className="set-row">
        <div className="set-label">
          <h2>Providers</h2>
          <p>CertifyPro sends through Brevo and Resend and switches to the other when one reaches its daily limit. Gmail SMTP is the fallback.</p>
          <p className="summary">Configured on the server with environment variables, not here.</p>
        </div>
        <div className="set-panel">
          <div className="switch-row">
            <div>
              <b>Gmail SMTP</b> {health.data ? <span className={`pill ${health.data.credentials_ok ? "positive" : "warning"}`} style={{ marginLeft: 8 }}>{health.data.credentials_ok ? "Configured" : "Not configured"}</span> : null}
              <p>
                <span className="mono">SENDER_EMAIL</span> and <span className="mono">APP_PASSWORD</span> (a Google app password).
              </p>
            </div>
          </div>
          {quota.error ? (
            <div style={{ marginTop: 16 }}>
              <BlockError message="Couldn't read provider limits." onRetry={quota.reload} />
            </div>
          ) : (
            entries
              .filter(([k]) => k !== "total")
              .map(([k, v]) => (
                <div className="switch-row" key={k}>
                  <div style={{ flex: 1 }}>
                    <b style={{ textTransform: "capitalize" }}>{k}</b>
                    <p>
                      {int(v.used)} of {int(v.limit)} emails used today · {int(v.remaining)} left
                    </p>
                    <div className="progress" style={{ height: 6, marginTop: 10 }} aria-hidden="true">
                      <i style={{ width: `${v.limit ? Math.min(100, (v.used / v.limit) * 100) : 0}%`, background: "var(--muted)" }} />
                    </div>
                  </div>
                </div>
              ))
          )}
        </div>
      </div>
      <div className="set-row">
        <div className="set-label">
          <h2>Verification links</h2>
          <p>The QR code on each PDF and the claim link in each email point here.</p>
        </div>
        <div className="set-panel">
          <div className="field">
            <label htmlFor="vb">Base address</label>
            <input id="vb" className="input" readOnly value={window.location.origin} />
            <span className="hint">
              Set by <span className="mono">VERIFY_BASE_URL</span> on the server. It must be the public address recipients can open.
            </span>
          </div>
        </div>
      </div>
    </>
  );
}

function ApiSection() {
  const keys = useResource(() => getJson<IntegrationKey[]>("/api/v1/integration-keys"));
  const toast = useToast();
  const confirm = useConfirm();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<{ name: string; api_key: string } | null>(null);
  const active = (keys.data ?? []).filter((k) => !k.revoked_at);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await sendJson<{ name: string; api_key: string }>("/api/v1/integration-keys", "POST", { name: name.trim() });
      setCreated(r);
      setName("");
      await keys.reload();
    } catch (err) {
      toast.err(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (k: IntegrationKey) => {
    const ok = await confirm({
      title: `Revoke “${k.name}”?`,
      body: "Anything using this key (a Google Form script, Zapier, your own code) stops working at once.",
      confirm: "Revoke key",
      danger: true,
    });
    if (!ok) return;
    try {
      await sendJson(`/api/v1/integration-keys/${k.id}`, "DELETE");
      toast.ok(`“${k.name}” revoked.`);
      await keys.reload();
    } catch (err) {
      toast.err(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <>
      <div className="set-row">
        <div className="set-label">
          <h2>Integration keys</h2>
          <p>Let a Google Form, Zapier, Make, n8n or your own code issue certificates. Up to 10 active keys; 120 requests a minute each.</p>
          <p className="summary">
            {int(active.length)} active of 10
          </p>
        </div>
        <div className="set-panel">
          <form onSubmit={create} className="field">
            <label htmlFor="k-name">New key name</label>
            <div className="joined">
              <input id="k-name" className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Hackathon registration form" maxLength={100} />
              <button className="btn" disabled={!name.trim() || busy || active.length >= 10}>
                {busy ? <Spinner /> : <Icon name="plus" />} Create
              </button>
            </div>
          </form>
          <div style={{ marginTop: 20 }}>
            {keys.error ? (
              <BlockError message="Couldn't load keys." onRetry={keys.reload} />
            ) : (keys.data ?? []).length === 0 && !keys.loading ? (
              <p className="muted">No keys yet.</p>
            ) : (
              <table className="data">
                <thead>
                  <tr>
                    <th>Key</th>
                    <th className="num hidden-sm">Last used</th>
                    <th style={{ width: 80 }}>
                      <span className="visually-hidden">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {(keys.data ?? []).map((k) => (
                    <tr key={k.id}>
                      <td>
                        <span className="cell-two">
                          <b style={{ color: k.revoked_at ? "var(--faint)" : undefined }}>{k.name}</b>
                          <span>
                            <span className="mono">{k.prefix}…</span> · created {date(k.created_at)}
                          </span>
                        </span>
                      </td>
                      <td className="num muted hidden-sm">{k.last_used_at ? ago(k.last_used_at) : <span className="dash">—</span>}</td>
                      <td style={{ textAlign: "right" }}>
                        {k.revoked_at ? (
                          <span className="pill plain">Revoked</span>
                        ) : (
                          <button className="text-action danger small" onClick={() => revoke(k)}>
                            Revoke
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
      <div className="set-row">
        <div className="set-label">
          <h2>Issue from code</h2>
          <p>One recipient per request. Send an Idempotency-Key so a retried request never issues twice.</p>
          <a className="card-link" style={{ marginTop: 16 }} href="/docs" target="_blank" rel="noreferrer">
            Full API reference <Icon name="external" />
          </a>
        </div>
        <div className="set-panel">
          <pre className="code">{`curl -X POST ${window.location.origin}/api/v1/credentials \\
  -H "X-API-Key: cp_live_…" \\
  -H "Idempotency-Key: form-response-1042" \\
  -H "Content-Type: application/json" \\
  -d '{"name": "Laukik Rathod",
       "email": "laukik.rathod@example.org",
       "event_name": "Orbit 2026"}'`}</pre>
        </div>
      </div>

      {created ? <NewKeyDialog created={created} onClose={() => setCreated(null)} /> : null}
    </>
  );
}

function NewKeyDialog({ created, onClose }: { created: { name: string; api_key: string }; onClose: () => void }) {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  useEffect(() => setCopied(false), [created]);
  return (
    <Dialog onClose={onClose} labelledBy="newkey-title">
      <h2 id="newkey-title">Copy “{created.name}” now</h2>
      <p>This is the only time the full key is shown. Store it somewhere safe, like your form script's properties.</p>
      <div className="joined" style={{ marginTop: 20 }}>
        <input className="input mono" readOnly value={created.api_key} onFocus={(e) => e.target.select()} aria-label="API key" />
        <button
          className="btn"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(created.api_key);
              setCopied(true);
            } catch {
              toast.err("Couldn't copy. Select the key and copy it by hand.");
            }
          }}
        >
          <Icon name={copied ? "check" : "copy"} /> {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <div className="dialog-actions">
        <button className="btn btn-primary" onClick={onClose}>
          Done
        </button>
      </div>
    </Dialog>
  );
}

function DataSection() {
  const { org } = useAuth();
  const { counts, refreshAll } = useWorkspace();
  const toast = useToast();
  const confirm = useConfirm();
  const [busy, setBusy] = useState<string | null>(null);

  const run = async (key: string, fn: () => Promise<unknown>, done: string) => {
    setBusy(key);
    try {
      await fn();
      toast.ok(done);
      await refreshAll();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <div className="set-row">
        <div className="set-label">
          <h2>Send everything again</h2>
          <p>Marks all {int(counts.total)} recipients as not sent, so the next send emails every one of them again.</p>
        </div>
        <div className="set-panel">
          <div className="switch-row">
            <div>
              <b>Reset delivery status</b>
              <p>Certificates, links and claims are kept. Only the sent and failed marks are cleared.</p>
            </div>
            <button
              className="btn"
              disabled={busy !== null || counts.total === 0}
              onClick={async () => {
                const ok = await confirm({
                  title: `Reset ${int(counts.total)} recipients to “not sent”?`,
                  body: "The next send emails every one of them again, including people who already have their certificate.",
                  confirm: "Reset statuses",
                  danger: true,
                });
                if (ok) await run("reset", () => sendJson("/reset-status", "POST"), "Every recipient is marked as not sent.");
              }}
            >
              {busy === "reset" ? <Spinner /> : null} Reset
            </button>
          </div>
        </div>
      </div>
      <div className="set-row">
        <div className="set-label">
          <h2 className="bad">Delete all recipients</h2>
          <p>Removes every recipient and their PDFs. Their QR codes will show “Not found”. This can't be undone.</p>
        </div>
        <div className="set-panel">
          <div className="switch-row">
            <div>
              <b>{int(counts.total)} recipients</b>
              <p>Download the ZIP from Certificates first if you need the PDFs.</p>
            </div>
            <button
              className="btn btn-danger"
              disabled={busy !== null || counts.total === 0}
              onClick={async () => {
                const ok = await confirm({
                  title: `Delete all ${int(counts.total)} recipients?`,
                  body: "Every recipient record and PDF is deleted. Verification links stop working. This can't be undone.",
                  confirm: "Delete everything",
                  danger: true,
                  typeToConfirm: org?.slug ?? "delete",
                });
                if (ok) await run("delete", () => sendJson("/participants", "DELETE"), "All recipients deleted.");
              }}
            >
              {busy === "delete" ? <Spinner /> : <Icon name="trash" />} Delete all
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
