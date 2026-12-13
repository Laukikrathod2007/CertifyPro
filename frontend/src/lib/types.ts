// Shapes returned by app/main.py. Field names follow the backend exactly.

export interface User {
  email: string;
  full_name: string | null;
  is_active?: boolean;
  /** The owner of this deployment: can review access requests. */
  is_admin?: boolean;
  pending_access_requests?: number;
}

export interface Organization {
  id: number;
  name: string;
  slug: string;
  website: string | null;
  created_at?: string;
}

export type DeliveryStatus = "pending" | "sent" | "failed" | "dispatched_to_backup" | "generated_offline" | string;

export interface Participant {
  id: number;
  name: string;
  display_name: string | null;
  email: string;
  status: DeliveryStatus;
  error_message: string | null;
  created_at: string | null;
  last_sent_at: string | null;
  attempts: number | null;
  certificate_file: string | null;
  verify_token: string | null;
  is_revoked: boolean;
  expires_at: string | null;
  event_name: string | null;
  claimed_at: string | null;
  email_opened_at: string | null;
}

export interface AnalyticsEvent {
  event_name: string;
  total: number;
  sent: number;
  opened: number;
  claimed: number;
  open_rate: number;
  claim_rate: number;
}

export interface Analytics {
  summary: {
    total: number;
    sent: number;
    pending: number;
    failed: number;
    email_opened: number;
    claimed: number;
    revoked: number;
    open_rate_pct: number;
    claim_rate_pct: number;
  };
  by_event: AnalyticsEvent[];
}

export interface Health {
  status: string;
  template_set: boolean;
  credentials_ok: boolean;
}

export interface LayoutField {
  id: string;
  label: string;
  visible: boolean;
  x: number;
  y: number;
  font_size: number;
  font_family: string;
  color: string;
  max_width: number;
  default_value?: string;
}

export interface Layout {
  version: number;
  name_x: number;
  name_y: number;
  font_size: number;
  font_family: string;
  color: string;
  max_width: number;
  extra_fields: LayoutField[];
}

export interface BuiltinTemplate {
  id: string;
  name: string;
  category: string;
  preview_url?: string;
}

export interface ImportPreviewRow {
  row: number;
  name: string;
  email: string;
  display_name: string;
  status: "ready" | "duplicate" | "invalid";
  issue: string | null;
}

export interface ImportPreview {
  summary: { total: number; ready: number; skipped: number; invalid: number };
  sample_rows: ImportPreviewRow[];
  issues: { row: number; issue?: string; reason?: string; email?: string; name?: string }[];
  ignored_columns: string[];
  custom_attributes: string[];
  issues_truncated: number;
  sheet_url?: string;
  export_url?: string;
}

export interface ImportResult {
  summary: { total: number; processed?: number; generated?: number; sent?: number; failed: number; skipped: number };
}

export interface Job {
  job_id: string;
  done: boolean;
  status: "queued" | "running" | "completed" | "failed" | string;
  total: number;
  sent: number;
  failed: number;
  skipped: number;
  last_error: string | null;
  created_at: number;
}

export interface QuotaEntry {
  used: number;
  limit: number;
  remaining: number;
}
export type Quota = Record<string, QuotaEntry | unknown>;

export interface IntegrationKey {
  id: number;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

export interface EmailDesign {
  id: string;
  name: string;
  description: string;
  dark: boolean;
  swatch: { ground: string; card: string; ink: string; muted: string; button: string; accent: string | null };
}

export interface EmailDesigns {
  templates: EmailDesign[];
  selected: string;
}

export type AccessStatus = "pending" | "approved" | "declined" | "registered";

export interface AccessRequest {
  id: number;
  name: string;
  email: string;
  organization: string;
  role: string | null;
  use_case: string | null;
  volume: string | null;
  message: string | null;
  status: AccessStatus;
  invite_state: "active" | "expired" | null;
  created_at: string | null;
  decided_at: string | null;
  invite_expires_at: string | null;
  registered_at: string | null;
}

export interface AccessRequestList {
  requests: AccessRequest[];
  counts: Record<AccessStatus, number>;
}
