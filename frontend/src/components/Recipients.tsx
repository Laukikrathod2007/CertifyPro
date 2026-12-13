import { useState } from "react";
import { sendJson } from "../lib/api";
import {
  ago,
  claimUrl,
  date,
  dateTime,
  initials,
  isoDay,
  personHue,
  personName,
  stageLabel,
  stageOf,
  verifyUrl,
  type Stage,
} from "../lib/format";
import type { Participant } from "../lib/types";
import { Drawer, useConfirm, useToast } from "./Feedback";
import { Icon } from "./Icon";

const stagePillClass: Record<Stage, string> = {
  pending: "",
  failed: "negative",
  sent: "",
  opened: "lit",
  claimed: "lit",
  revoked: "negative",
  expired: "warning",
};

export function StagePill({ stage }: { stage: Stage }) {
  return <span className={`pill ${stagePillClass[stage]}`}>{stageLabel[stage]}</span>;
}

export function Avatar({ name, size = 32 }: { name: string; size?: number }) {
  const hue = personHue(name);
  return (
    <span
      className="avatar"
      style={{ width: size, height: size, background: `hsl(${hue} 22% 20%)`, color: `hsl(${hue} 55% 80%)` }}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  );
}

/* ---------- the batch facade ---------- */

const facadeOrder: Stage[] = ["claimed", "opened", "sent", "pending", "failed", "revoked", "expired"];

/**
 * Every recipient is one window, like the facade on the landing page: dark until the certificate
 * goes out, a grey pane once it is delivered, dim amber when the email is opened, fully lit when
 * the person claims it. A failed send is an outlined pane; revoked or expired panes are hatched.
 */
export function Facade({
  people,
  onPick,
  max = 600,
}: {
  people: Participant[];
  onPick?: (p: Participant) => void;
  max?: number;
}) {
  const sorted = [...people].sort((a, b) => facadeOrder.indexOf(stageOf(a)) - facadeOrder.indexOf(stageOf(b)));
  const shown = sorted.slice(0, max);
  return (
    <>
      <div className="facade" role="list" aria-label={`${people.length} recipients, one window each`}>
        {shown.map((p) => {
          const stage = stageOf(p);
          const label = `${personName(p)}: ${stageLabel[stage]}`;
          return onPick ? (
            <button
              key={p.id}
              type="button"
              role="listitem"
              className="win"
              data-stage={stage}
              title={label}
              aria-label={label}
              onClick={() => onPick(p)}
            />
          ) : (
            <span key={p.id} role="listitem" className="win" data-stage={stage} title={label} aria-label={label} />
          );
        })}
      </div>
      {people.length > max ? (
        <p className="meta" style={{ marginTop: 8 }}>
          Showing the first {max} of {people.length} windows.
        </p>
      ) : null}
    </>
  );
}

export function FacadeLegend({ counts }: { counts: Record<Stage, number> }) {
  const items: Stage[] = ["claimed", "opened", "sent", "pending", "failed", "revoked", "expired"];
  return (
    <div className="legend">
      {items
        .filter((s) => counts[s] > 0 || s === "claimed" || s === "pending")
        .map((s) => (
          <span key={s}>
            <i className="win" data-stage={s} aria-hidden="true" />
            {stageLabel[s]} <b>{counts[s]}</b>
          </span>
        ))}
    </div>
  );
}

/* ---------- one recipient ---------- */

export function RecipientDrawer({
  person,
  onClose,
  onChanged,
}: {
  person: Participant;
  onClose: () => void;
  onChanged: () => void | Promise<void>;
}) {
  const toast = useToast();
  const confirm = useConfirm();
  const [busy, setBusy] = useState(false);
  const [expiry, setExpiry] = useState(person.expires_at ? isoDay(person.expires_at) : "");
  const [eventName, setEventName] = useState(person.event_name ?? "");
  const stage = stageOf(person);
  const name = personName(person);
  const verify = verifyUrl(person.verify_token);
  const claim = claimUrl(person.verify_token);

  const run = async (fn: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try {
      await fn();
      toast.ok(done);
      await onChanged();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const copy = async (text: string, what: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.ok(`${what} copied`);
    } catch {
      toast.err("Couldn't copy. Select the link and copy it by hand.");
    }
  };

  return (
    <Drawer title="Recipient" onClose={onClose}>
      <div className="person" style={{ marginBottom: 16 }}>
        <Avatar name={name} size={44} />
        <div className="cell-two" style={{ minWidth: 0 }}>
          <b style={{ fontSize: 16 }}>{name}</b>
          <span>{person.email || "No email address"}</span>
        </div>
      </div>
      <div className="row" style={{ marginBottom: 20, flexWrap: "wrap" }}>
        <StagePill stage={stage} />
        {person.status === "dispatched_to_backup" ? <span className="pill plain">Sent to backup address</span> : null}
      </div>

      {person.error_message && stage === "failed" ? (
        <div className="form-error" style={{ marginTop: 0, marginBottom: 20 }}>
          Last send failed: {person.error_message}
        </div>
      ) : null}

      <dl className="kv">
        <dt>Event</dt>
        <dd>{person.event_name || <span className="dash">—</span>}</dd>
        <dt>Imported</dt>
        <dd>{dateTime(person.created_at)}</dd>
        <dt>Last sent</dt>
        <dd>
          {person.last_sent_at ? `${dateTime(person.last_sent_at)} (${ago(person.last_sent_at)})` : <span className="dash">—</span>}
        </dd>
        <dt>Attempts</dt>
        <dd className="num">{person.attempts ?? 0}</dd>
        <dt>Opened</dt>
        <dd>{person.email_opened_at ? dateTime(person.email_opened_at) : <span className="dash">—</span>}</dd>
        <dt>Claimed</dt>
        <dd>{person.claimed_at ? dateTime(person.claimed_at) : <span className="dash">—</span>}</dd>
        <dt>Expires</dt>
        <dd>{person.expires_at ? date(person.expires_at) : "Never"}</dd>
        <dt>Certificate ID</dt>
        <dd className="mono">{person.verify_token ? `${person.verify_token.slice(0, 8)}…` : "—"}</dd>
      </dl>

      {verify ? (
        <div style={{ marginTop: 24 }}>
          <div className="label" style={{ marginBottom: 8 }}>
            Public links
          </div>
          <div className="stack" style={{ ["--gap" as string]: "8px" }}>
            <div className="joined">
              <input className="input input-sm" style={{ height: 40 }} readOnly value={verify} aria-label="Verification link" onFocus={(e) => e.target.select()} />
              <button className="btn" onClick={() => copy(verify, "Verification link")}>
                <Icon name="copy" /> Copy
              </button>
            </div>
            <div className="row" style={{ flexWrap: "wrap" }}>
              <a className="btn btn-sm" href={verify} target="_blank" rel="noreferrer">
                <Icon name="shield" /> Open verify page
              </a>
              {claim ? (
                <a className="btn btn-sm" href={claim} target="_blank" rel="noreferrer">
                  <Icon name="external" /> Open claim page
                </a>
              ) : null}
              {person.certificate_file ? (
                <a className="btn btn-sm" href={`/certificate/${person.verify_token}/download`}>
                  <Icon name="download" /> PDF
                </a>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}

      <form
        style={{ marginTop: 28 }}
        onSubmit={(e) => {
          e.preventDefault();
          void run(
            () =>
              sendJson(`/participants/${person.id}/expiry`, "POST", {
                expires_at: expiry || null,
                event_name: eventName,
              }),
            "Certificate details saved",
          );
        }}
      >
        <div className="label" style={{ marginBottom: 12 }}>
          Certificate details
        </div>
        <div className="row-fields">
          <div className="field">
            <label htmlFor="d-event">Event label</label>
            <input id="d-event" className="input" value={eventName} onChange={(e) => setEventName(e.target.value)} placeholder="e.g. Orbit 2026" />
          </div>
          <div className="field">
            <label htmlFor="d-exp">Expires on</label>
            <input id="d-exp" className="input" type="date" value={expiry} onChange={(e) => setExpiry(e.target.value)} />
          </div>
        </div>
        <div className="row" style={{ justifyContent: "flex-end", marginTop: 16 }}>
          <button className="btn" disabled={busy}>
            Save details
          </button>
        </div>
      </form>

      {stage !== "pending" ? (
        <div className="between" style={{ marginTop: 28, paddingTop: 20, borderTop: "1px solid var(--rule)" }}>
          <p className="muted" style={{ fontSize: 13 }}>
            Email this certificate again with a fresh PDF and QR code. This queues it; press Send to deliver it.
          </p>
          <button
            className="btn"
            disabled={busy}
            onClick={() => run(() => sendJson(`/participants/${person.id}/resend`, "POST"), `${name} is queued. Open Send to email it again.`)}
          >
            <Icon name="refresh" /> Send again
          </button>
        </div>
      ) : null}

      <div style={{ marginTop: 28, paddingTop: 20, borderTop: "1px solid var(--rule)" }}>
        {person.is_revoked ? (
          <div className="between">
            <p className="muted" style={{ fontSize: 13 }}>
              The verify page shows this certificate as revoked.
            </p>
            <button
              className="btn"
              disabled={busy}
              onClick={() => run(() => sendJson(`/participants/${person.id}/restore`, "POST"), `${name}'s certificate is valid again`)}
            >
              <Icon name="undo" /> Restore
            </button>
          </div>
        ) : (
          <div className="between">
            <p className="muted" style={{ fontSize: 13 }}>
              Revoking keeps the PDF but anyone who scans the QR sees “Revoked”.
            </p>
            <button
              className="btn btn-danger"
              disabled={busy}
              onClick={async () => {
                const ok = await confirm({
                  title: `Revoke ${name}'s certificate?`,
                  body: "The verification page will show it as revoked from now on. You can restore it later.",
                  confirm: "Revoke certificate",
                  danger: true,
                });
                if (ok) await run(() => sendJson(`/participants/${person.id}/revoke`, "POST"), `${name}'s certificate is revoked`);
              }}
            >
              Revoke
            </button>
          </div>
        )}
      </div>
      <div className="between" style={{ marginTop: 20, paddingTop: 20, borderTop: "1px solid var(--rule)" }}>
        <p className="muted" style={{ fontSize: 13 }}>
          Erase this person's record, send history and PDF. Their QR code will stop working. This can't be undone.
        </p>
        <button
          className="btn btn-danger"
          disabled={busy}
          onClick={async () => {
            const ok = await confirm({
              title: `Erase ${name}'s data?`,
              body: "Their record, send history and certificate PDF are deleted for good. Anyone scanning their QR code will see “not found”.",
              confirm: "Erase data",
              danger: true,
            });
            if (!ok) return;
            setBusy(true);
            try {
              await sendJson(`/participants/${person.id}`, "DELETE");
              toast.ok(`${name}'s data was erased`);
              await onChanged();
              onClose();
            } catch (e) {
              toast.err(e instanceof Error ? e.message : String(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          Erase data
        </button>
      </div>
    </Drawer>
  );
}
