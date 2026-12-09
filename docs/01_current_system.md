# CertifyPro — Original System Snapshot

> Historical baseline written before the current reliability work. Its claims about authentication, migrations, integrations, and deployment may be outdated. For current behavior, see [implementation status](implementation_status.md) and the [production deployment guide](deployment_guide.md).

> What exists today, how it works, and where the hard limits are.

---

## What It Does

CertifyPro is a single-instance bulk certificate generation and email dispatch tool.

The core loop:
1. User uploads a PNG certificate template
2. User positions the name field on the template using a drag-and-drop canvas editor
3. User uploads a CSV of participant names and emails
4. System generates a personalized PDF for each participant
5. System emails each PDF to the participant via Gmail SMTP

That's it. One loop, done well.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+, FastAPI |
| PDF Engine | ReportLab |
| Database | SQLite (with PostgreSQL fallback via DATABASE_URL env var) |
| ORM | SQLAlchemy |
| CSV Processing | Pandas |
| Email | Python smtplib over Gmail SMTP SSL (port 465) |
| Frontend | Vanilla JavaScript (ES6+), HTML5, CSS3 |
| Build/Deploy | Render.com, Uvicorn |

---

## Project Structure

```
certificate_system/
├── app/
│   ├── static/                  # Built frontend (HTML/JS/CSS)
│   ├── main.py                  # FastAPI routes and API logic
│   ├── certificate_generator.py # PDF rendering via ReportLab
│   ├── email_service.py         # SMTP dispatch engine
│   ├── models.py                # SQLAlchemy models
│   ├── database.py              # DB engine, session, init, migrations
│   └── __init__.py
├── templates/
│   └── certificate.png          # The active certificate template
├── generated/                   # Output PDFs (ephemeral on cloud)
├── layout.json                  # Saved name position + font config
├── .env                         # SENDER_EMAIL, APP_PASSWORD
├── render.yaml                  # Render.com deployment config
└── start_dashboard.bat          # Windows one-click local launcher
```

---

## Database Schema

### `participants` table

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| name | String(255) | Full name from CSV |
| display_name | String(255) | Name printed on certificate |
| email | String(255) | Recipient email |
| status | String(50) | pending / sent / failed |
| error_message | Text | Last error if failed |
| certificate_file | String(500) | Filename of generated PDF |
| created_at | DateTime | Row creation timestamp |
| last_sent_at | DateTime | Last email attempt timestamp |
| attempts | Integer | Total send attempts |

### `send_attempts` table

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| participant_id | Integer | FK → participants.id |
| status | String(50) | sent / failed |
| error_message | Text | Error detail if failed |
| attempted_at | DateTime | Attempt timestamp |

---

## API Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Serve frontend SPA |
| GET | `/health` | Check template + credentials status |
| POST | `/upload-template` | Upload PNG certificate template |
| GET | `/template-preview` | Serve current template image |
| DELETE | `/template` | Delete current template |
| GET | `/layout` | Get saved layout config |
| POST | `/layout` | Save layout + regenerate all PDFs |
| GET | `/preview` | Preview PDF for a single name |
| POST | `/preview-live` | Preview PDF with unsaved layout |
| POST | `/generate-certificates` | Import CSV → create participant records |
| POST | `/generate-pending` | Generate PDFs for all pending participants |
| POST | `/send-emails` | Send emails to all pending participants |
| POST | `/retry-failed` | Retry all failed participants |
| GET | `/status` | Get all participant statuses |
| DELETE | `/participants` | Clear all records and generated PDFs |
| POST | `/reset-status` | Reset all to pending for re-send |
| GET | `/download-certificates` | Download all PDFs as ZIP |
| GET | `/generated/{filename}` | Download a single PDF |

---

## The Good Parts

**Ratio-based coordinate system**
Layout positions are stored as float ratios (0.0–1.0) relative to page dimensions, not absolute pixels. This means the preview on screen matches the exported PDF exactly, regardless of template resolution. Most tools get this wrong. This implementation gets it right.

**Lightweight migration system**
Instead of Alembic, the `init_db()` function checks for missing columns via `PRAGMA table_info` and applies `ALTER TABLE` statements on startup. Means zero setup friction — just run and it works.

**Column alias normalization**
The CSV parser normalizes common column name variants (`full name`, `email address`, `participant`, etc.) to canonical names before processing. Reduces user error significantly.

**PostgreSQL fallback**
`database.py` reads `DATABASE_URL` from environment. If set to a Postgres URL (Neon, Supabase, Render Postgres), it uses that instead of SQLite. The `postgres://` → `postgresql://` prefix fix is already handled.

---

## Current Hard Limits

### 1. No authentication
Anyone who knows the URL has full admin access. Can delete all participants, upload templates, send emails from your credentials. Cannot be shared or deployed publicly as-is.

### 2. Email sending is synchronous and blocking
The `/send-emails` route loops through every participant, generates a PDF, sends an email, and sleeps 1 second between each. 200 participants = ~3-4 minutes of a blocked HTTP request. The connection will time out on most hosting platforms before it finishes. There is no background queue.

### 3. Generated PDFs live on disk
The `generated/` folder is on the server filesystem. On Render free tier (and most PaaS), the filesystem is ephemeral — every new deploy wipes it. PDFs are gone on redeploy.

### 4. Single tenant, single template
One template, one layout, one set of SMTP credentials, one participant table. There is no concept of organizations, events, or users. Everything shares the same bucket.

### 5. No certificate verification
A generated PDF has no unique identifier. There is no way to verify whether a certificate is real or forged. The certificate has no trust value outside of the issuer's word.

### 6. Broken deployment config
`render.yaml` references `cd frontend && npm install && npm run build` but no `frontend/` directory exists. Deployment to Render is currently broken.

### 7. Gmail SMTP ceiling
Gmail App Passwords cap at roughly 500 emails per day. There is no dynamic throttle, no provider failover, and no bounce/failure tracking beyond the local database.

### 8. No progress feedback
Once `/send-emails` is called, the frontend has no real-time visibility into progress. No WebSocket, no polling endpoint that returns per-second updates.

---

## Summary

The core engine — template ingestion, ratio-based PDF rendering, CSV parsing, email dispatch — is solid and well-written. The project is a powerful internal tool. It is not yet a product. The gap is auth, persistence, async processing, and multi-tenancy. Those four things are what the next phase is about.
