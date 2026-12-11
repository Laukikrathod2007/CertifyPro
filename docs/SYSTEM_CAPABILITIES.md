# CertifyPro — Complete System Capabilities & Operation Methods

This document covers every method of operating CertifyPro and every capability the system currently has. Nothing speculative — only what is built, tested, and working.

---

## Part 1: The Three Ways to Operate CertifyPro

### Method A: Manual Dashboard (CSV Upload Flow)

The organizer logs in, uploads a CSV, reviews, generates, and dispatches certificates manually through the web dashboard.

```mermaid
flowchart LR
    A["Login"] --> B["Pick Template"]
    B --> C["Position Name on Canvas"]
    C --> D["Upload CSV"]
    D --> E["Preview & Validate"]
    E --> F["Generate PDFs"]
    F --> G["Send Emails"]
    G --> H["Monitor Progress"]
```

**When to use:** One-time batch events — college fests, hackathons, workshops where you already have the participant list in a spreadsheet.

---

### Method B: Google Forms Auto-Pipeline (Real-Time, Zero-Touch)

A Google Form is connected to CertifyPro via Apps Script. When a person fills the form, their certificate is generated and emailed automatically within 5–15 seconds. No organizer intervention after initial setup.

```mermaid
flowchart LR
    A["Person Fills Google Form"] --> B["Apps Script Fires"]
    B --> C["POST /api/v1/credentials"]
    C --> D["Background Worker Generates PDF"]
    D --> E["Brevo / Resend Sends Email"]
    E --> F["Person Gets Certificate in Inbox"]
```

**When to use:** Live events, registrations, course completions, webinar attendance — any scenario where certificates should go out immediately as people register/complete.

---

### Method C: External Platform Integration (API-Driven)

Any platform that can send an HTTP POST (Zapier, Make, n8n, Typeform, Airtable, Eventbrite, Moodle, custom code) calls the same API endpoint. Same result — instant certificate generation and delivery.

```mermaid
flowchart LR
    A["Any Trigger Source"] --> B["HTTP POST /api/v1/credentials"]
    B --> C["Auto Generate + Auto Email"]
```

**When to use:** When your participant data lives in another system (LMS, CRM, event platform, custom app).

---

## Part 2: Complete System Capabilities

### 🔐 Authentication & Access Control

| Capability | Endpoint | Details |
|---|---|---|
| First admin registration (one-time lock) | `POST /auth/register` | Only works once. After first admin is created, endpoint is locked. Production requires `BOOTSTRAP_ADMIN_TOKEN`. |
| Admin login | `POST /auth/login` | Returns JWT bearer token (24-hour expiry). |
| Session verification | `GET /auth/me` | Returns current user identity + organization. |
| Setup check | `GET /auth/setup-required` | Tells the frontend if initial setup is needed. |

---

### 🏢 Organization & Multi-Tenancy

| Capability | Endpoint | Details |
|---|---|---|
| Create organization | `POST /organizations` | Name, slug (for public URLs), website. One org per user. |
| View organization | `GET /organizations/me` | Returns org details or `setup_required: true`. |
| Update organization | `PUT /organizations/me` | Change name, slug, website. Slug uniqueness enforced. |

**Data isolation:** All participants, certificates, templates, layouts, analytics, and jobs are scoped to the owning organization. Two organizations cannot see each other's data.

---

### 🎨 Template Studio

| Capability | Endpoint | Details |
|---|---|---|
| List built-in templates | `GET /builtin-templates` | Returns available presets with IDs, names, categories, preview URLs. |
| Preview template thumbnail | `GET /builtin-templates/{id}/preview` | Returns PNG image stream. |
| Activate built-in template | `POST /builtin-templates/{id}/use` | Copies to active template slot. |
| Upload custom template | `POST /upload-template` | PNG or JPEG, max 10 MB. Recommended 1920×1357. |
| Preview active template | `GET /template-preview` | Returns the currently active template image. |
| Delete custom template | `DELETE /template` | Removes custom template, falls back to default. |
| Read template config | `GET /template-config` | Canvas position ratios, font size, color. |
| Save template config | `POST /template-config` | Saves x/y ratios, font size, color, sample name. |

---

### 📐 Layout & Canvas Positioning

| Capability | Endpoint | Details |
|---|---|---|
| Get active layout | `GET /layout` | Returns org-scoped layout with all field positions. |
| Save layout | `POST /layout` | Validates ratios (0.0–1.0), hex colors, font families. Auto-regenerates all existing certificate PDFs. |
| Preview with sample name | `GET /preview?name=Jane+Doe` | Returns a real vector PDF rendered with the current template + layout. |
| Live preview (no persist) | `POST /preview-live` | Renders PDF without saving layout changes. |

**Layout schema supports:**
- Primary recipient name (x, y, font_size, font_family, color, max_width)
- Extra fields: certificate title, issue date, issuer name, custom fields
- All coordinates are float ratios (0.0–1.0) relative to template dimensions
- Auto-shrink: if name overflows max_width, font shrinks down to 10pt

---

### 📥 CSV Ingestion & Participant Management

| Capability | Endpoint | Details |
|---|---|---|
| Dry-run CSV validation | `POST /preview-import` | Validates headers, shows sample rows, counts ready/duplicate/invalid. No records created. |
| Import CSV + generate certs | `POST /generate-certificates` | Imports participants, skips duplicates, assigns verify tokens. |
| Legacy CSV upload | `POST /upload` | Alternate import path (same dedup logic). |
| View all participants | `GET /status` | Returns full participant list with statuses, tokens, event names, tracking data. |
| Delete all participants | `DELETE /participants` | Purges participant table and generated files. |
| Reset all to pending | `POST /reset-status` | Resets all participant statuses to "pending" for re-processing. |

**CSV features:**
- Case-insensitive header matching (`name`, `Full Name`, `Recipient`, `Participant Name` all work)
- Email aliases: `email`, `e-mail`, `email address`
- In-batch dedup: duplicate emails within same CSV skipped
- Cross-batch dedup: emails already in database skipped
- Validation: max 255 chars for name, max 320 chars for email, must contain `@`, no whitespace in email

---

### 📄 Certificate Generation Engine

| Capability | Endpoint | Details |
|---|---|---|
| Generate pending certificates | `POST /generate-pending` | Generates PDFs for all participants missing a certificate file. |
| Download single certificate (organizer) | `GET /generated/{filename}` | Authenticated, path-traversal guarded. |
| Download single certificate (recipient) | `GET /certificate/{token}/download` | Public, resolved via verify token. |
| Download all as ZIP | `GET /download-certificates` | Streams ZIP archive of all generated PDFs. |

**PDF engine specs:**
- ReportLab vector rendering (not rasterized — certificates are sharp at any zoom)
- Supported fonts: Helvetica, Helvetica-Bold, Times-Roman, Times-Bold, Courier, Courier-Bold
- QR code auto-placed in bottom corner (7% of page width) encoding `{VERIFY_BASE_URL}/verify/{token}`
- Unique filenames: `Certificate_{sanitized_name}_{sanitized_email}.pdf`

---

### 📧 Email Dispatch System

| Capability | Endpoint | Details |
|---|---|---|
| Send all pending | `POST /send-emails` | Queues async background job. Returns `job_id` immediately. |
| Poll job progress | `GET /job/{job_id}` | Returns total/sent/failed/skipped/status/last_error. |
| Retry failed only | `POST /retry-failed` | Re-attempts only participants with status "failed". |

**Dispatch mechanics:**
- Background worker thread with database lease lock (prevents duplicate sends across restarts)
- 1-second delay between sends (respects Gmail/SES rate limits)
- Each send attempt is logged to `send_attempts` table (full audit trail)
- Worker crash recovery: if worker dies, lease expires in 120 seconds, scheduler reclaims and resumes
- Scheduler polls every 5 seconds for queued/expired-lease jobs
- Custom subject line and message body with dynamic variables
- Rich HTML email with PDF attachment + claim URL + tracking pixel

---

### ✅ Public Verification & Recipient Experience

| Capability | Endpoint | Auth | Details |
|---|---|---|---|
| Verify certificate | `GET /verify/{token}` | None | Public HTML page showing: recipient name, event, issuer, issue date, valid/revoked/expired status, LinkedIn share. |
| Claim certificate | `GET /claim/{token}` | None | Recipient portal: PDF download, PNG export, "Add to LinkedIn Profile" button. Records `claimed_at`. |
| Download certificate | `GET /certificate/{token}/download` | None | Direct PDF stream for the recipient. |
| Email open tracking | `GET /track/open/{token}` | None | Invisible 1x1 PNG pixel. Records `email_opened_at` (first open only). |

**Verification states rendered:**
- ✅ Valid → `verify.html` (green badge, full details, download + LinkedIn share)
- 🚫 Revoked → `verify_revoked.html` (red badge, revocation notice)
- ⏰ Expired → `verify_expired.html` (orange badge, expiry date shown)
- ❌ Not Found → `verify_not_found.html` (404 page)

---

### 🔄 Certificate Lifecycle Management

| Capability | Endpoint | Details |
|---|---|---|
| Revoke certificate | `POST /participants/{id}/revoke` | Sets `is_revoked = true`. Public verification page shows "Revoked". |
| Restore certificate | `POST /participants/{id}/restore` | Clears revocation. Certificate becomes valid again. |
| Set expiry date | `POST /participants/{id}/expiry` | Sets `expires_at` timestamp. After that date, verification shows "Expired". Can also update `event_name`. |

---

### 🔗 External Integrations (API-Driven Issuing)

| Capability | Endpoint | Auth | Details |
|---|---|---|---|
| Create API key | `POST /api/v1/integration-keys` | Bearer | Returns full key once (stored as hash). |
| List API keys | `GET /api/v1/integration-keys` | Bearer | Shows key prefix, name, created date, last used. |
| Revoke API key | `DELETE /api/v1/integration-keys/{id}` | Bearer | Permanently disables the key. |
| Issue single credential | `POST /api/v1/credentials` | X-API-Key | Creates participant + queues generation + email job. |
| Issue batch credentials | `POST /api/v1/credentials/batch` | X-API-Key | High-throughput batch API (up to 500 recipients) with auto-dedup & optional auto-dispatch. |
| Google Sheets dry-run preview | `POST /api/v1/integrations/google-sheets/preview` | Bearer | Previews rows, columns, and duplicates from a live Google Sheet URL without committing. |
| Google Sheets live sync | `POST /api/v1/integrations/google-sheets/sync` | Bearer | Zero-touch sync from Google Sheet URL: auto-dedup, auto-generate PDFs, optional auto-dispatch. |
| Poll integration job | `GET /api/v1/jobs/{job_id}` | X-API-Key | Track certificate generation/delivery progress. |
| Google Apps Script starter | `GET /integration-assets/google-forms.gs` | Bearer | Returns ready-to-paste Apps Script code. |

**Integration safeguards:**
- Idempotency: `Idempotency-Key` header prevents duplicate certificates from retried requests
- Rate limiting: 120 requests per minute per API key
- Conflict handling: returns `409` with `Retry-After` if another dispatch is active
- Key security: only SHA-256 hash stored in database, full key shown once at creation

**Compatible platforms:** Google Forms (native starter), Zapier, Make.com, n8n, Power Automate, Typeform, Airtable, Eventbrite, Unstop, Devfolio, Moodle, Canvas LMS, custom webhooks.

---

### 📊 Analytics & Tracking

| Capability | Endpoint | Details |
|---|---|---|
| Full analytics dashboard | `GET /analytics` | Aggregate summary + per-event breakdown. |
| Debug info | `GET /debug-info` | Participant count for the current org. |

**Analytics data returned:**
```json
{
  "summary": {
    "total": 500,
    "sent": 480,
    "pending": 5,
    "failed": 15,
    "email_opened": 312,
    "claimed": 198,
    "revoked": 3,
    "open_rate_pct": 65.0,
    "claim_rate_pct": 41.3
  },
  "by_event": [
    {
      "event_name": "AI Hackathon 2026",
      "total": 250,
      "sent": 245,
      "opened": 180,
      "claimed": 120,
      "open_rate": 73.5,
      "claim_rate": 49.0
    }
  ]
}
```

---

### 🛡️ Security & Operations

| Capability | Endpoint | Details |
|---|---|---|
| Health check (liveness) | `GET /health` | Returns `{ "status": "ok" }` |
| Readiness check | `GET /ready` | Returns `{ "status": "ready" }` with DB connectivity verification |
| Email quota | `GET /email-quota` | Brevo and Resend usage for today: used, limit, remaining |

**Security features built-in:**
- JWT bearer authentication with bcrypt password hashing
- Security headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Content-Security-Policy`, HSTS (production)
- Path traversal guards on all file-serving endpoints
- CORS configured via `CORS_ALLOWED_ORIGINS` environment variable
- API keys stored as SHA-256 hashes (never stored in plaintext)
- Bootstrap admin registration locked after first user
- Production mode rejects SQLite and requires secret configuration

---

## Part 3: Total Count

| Category | Count |
|---|---|
| **Total API Endpoints** | 61 |
| **Database Models** | 9 (User, BootstrapClaim, Organization, Participant, SendAttempt, EmailJob, EmailQuota, IntegrationKey, IntegrationEvent) |
| **Automated Tests** | 82 (81 passing, 1 skipped without R2 credentials) |
| **Operation Methods** | 4 (Manual Dashboard, Google Forms Auto, Live Google Sheets URL Sync, External API) |
| **HTML Verification Pages** | 4 (valid, revoked, expired, not found) |
| **Integration Platforms** | 10+ (via universal API endpoint) |

