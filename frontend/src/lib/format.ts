import type { Participant } from "./types";

const intFmt = new Intl.NumberFormat("en-IN");
export const int = (n: number | null | undefined): string => (n == null ? "—" : intFmt.format(n));
export const pct = (n: number | null | undefined, digits = 1): string =>
  n == null || Number.isNaN(n) ? "—" : `${n.toFixed(digits)}%`;

/** Share of a whole as a percentage, rounded to one decimal; a dash when the whole is zero. */
export function share(part: number, whole: number): number | null {
  return whole > 0 ? Math.round((part / whole) * 1000) / 10 : null;
}

// The backend stores naive UTC timestamps (datetime.utcnow) and serialises them without a zone.
export function parseUtc(value: string | null | undefined): Date | null {
  if (!value) return null;
  const hasZone = /[zZ]|[+-]\d\d:?\d\d$/.test(value);
  const d = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}

const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

export function date(value: string | null | undefined): string {
  const d = parseUtc(value);
  return d ? dateFmt.format(d) : "—";
}

export function isoDay(value: string | null | undefined): string {
  const d = parseUtc(value);
  if (!d) return "—";
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function dateTime(value: string | null | undefined): string {
  const d = parseUtc(value);
  return d ? `${dateFmt.format(d)}, ${timeFmt.format(d)}` : "—";
}

/** "Just now", "12 min ago", "3 h ago", "Yesterday", "6 days ago", then the date. */
export function ago(value: string | null | undefined, now = Date.now()): string {
  const d = parseUtc(value);
  if (!d) return "—";
  const s = Math.round((now - d.getTime()) / 1000);
  if (s < 0) return dateFmt.format(d);
  if (s < 60) return "Just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  const days = Math.round(h / 24);
  if (days === 1) return "Yesterday";
  if (days < 30) return `${days} days ago`;
  return dateFmt.format(d);
}

/** Where a certificate stands for the person who received it, in the organizer's words. */
export type Stage = "pending" | "failed" | "sent" | "opened" | "claimed" | "revoked" | "expired";

export function isExpired(p: Participant, now = Date.now()): boolean {
  const d = parseUtc(p.expires_at);
  return !!d && d.getTime() < now;
}

export function stageOf(p: Participant): Stage {
  if (p.is_revoked) return "revoked";
  if (isExpired(p)) return "expired";
  // Queued to be sent again: waiting beats an earlier open or claim until it is delivered.
  if (p.status === "pending") return "pending";
  if (p.claimed_at) return "claimed";
  if (p.email_opened_at) return "opened";
  if (p.status === "failed") return "failed";
  if (p.status === "sent" || p.status === "dispatched_to_backup") return "sent";
  return "pending";
}

export const stageLabel: Record<Stage, string> = {
  pending: "Not sent yet",
  failed: "Send failed",
  sent: "Delivered",
  opened: "Opened",
  claimed: "Claimed",
  revoked: "Revoked",
  expired: "Expired",
};

export function personName(p: Participant): string {
  return (p.display_name || p.name || "").trim() || "Unnamed recipient";
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

/** A stable pale hue per person, so the same name always gets the same tint. */
export function personHue(seed: string): number {
  let h = 0;
  for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) >>> 0;
  // Step through the wheel in 67° jumps so neighbours in a list sit far apart.
  return ((h % 360) * 67) % 360;
}

export function verifyUrl(token: string | null): string | null {
  return token ? `${window.location.origin}/verify/${token}` : null;
}
export function claimUrl(token: string | null): string | null {
  return token ? `${window.location.origin}/claim/${token}` : null;
}
