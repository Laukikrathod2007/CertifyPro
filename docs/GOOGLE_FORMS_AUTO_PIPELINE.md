# CertifyPro — Google Forms → Auto Certificate Pipeline

## The Short Answer

**Yes, this already works.** When a person fills out a Google Form, a certificate is generated and emailed to them automatically — no manual step required from the organizer after the initial one-time setup.

---

## How It Works End-to-End

```mermaid
sequenceDiagram
    participant Student as Student / Attendee
    participant GF as Google Form
    participant GS as Google Apps Script
    participant API as CertifyPro API
    participant Worker as Background Worker
    participant SMTP as Email (SMTP)

    Student->>GF: Fills out Google Form (name, email, etc.)
    GF->>GS: Triggers onFormSubmit() instantly
    GS->>API: POST /api/v1/credentials<br/>X-API-Key: cp_live_xxx<br/>Idempotency-Key: google-form:sheet:row
    API->>API: Validates payload, deduplicates,<br/>creates Participant + EmailJob
    API-->>GS: 202 Accepted { job_id, participant_id }
    Note over Worker: Scheduler polls every 5s<br/>for queued jobs
    Worker->>Worker: Picks up queued job<br/>Claims DB lease
    Worker->>Worker: Generates vector PDF<br/>(ReportLab + QR code)
    Worker->>SMTP: Sends email with PDF attached<br/>+ claim URL + tracking pixel
    SMTP-->>Student: 📧 Certificate arrives in inbox!
    Student->>API: Clicks /claim/{token}<br/>Downloads PDF, adds to LinkedIn
```

### Typical Latency: **5–15 seconds** from form submission to email in inbox.

---

## One-Time Organizer Setup (5 Minutes)

The organizer does this **once** before the event/workshop:

### Step 1: Configure CertifyPro
1. Login to CertifyPro dashboard
2. Set up organization name, slug, and website
3. Select or upload a certificate template (PNG/JPEG, recommended 1920×1357)
4. Position the recipient name, event title, date, and QR code using the layout editor
5. Configure SMTP credentials (Gmail App Password, AWS SES, or custom SMTP)
6. Create an integration API key: `POST /api/v1/integration-keys`

### Step 2: Connect Google Form
1. Create the Google Form with at minimum: **Full Name** and **Email Address** fields
2. Open the linked Google Sheet → **Extensions → Apps Script**
3. Paste the contents of [`integrations/google-apps-script/Code.gs`](../integrations/google-apps-script/Code.gs)
4. Edit the `FIELD_NAME` and `FIELD_EMAIL` constants to match exact form question titles
5. Go to **Project Settings → Script Properties**, add:
   - `CERTIFYPRO_API_BASE` = `https://your-certifypro-domain.com`
   - `CERTIFYPRO_API_KEY` = the API key from Step 1
6. In Apps Script, go to **Triggers → Add Trigger**:
   - Function: `onFormSubmit`
   - Event source: From spreadsheet
   - Event type: On form submit
7. **Done.** Every form response now auto-generates and emails a certificate.

---

## What the Backend Already Handles

| Concern | How It's Handled |
|---|---|
| **Duplicate submissions** | Idempotency key (`google-form:{sheetId}:{rowNumber}`) prevents duplicate certificates. Same form response retried = returns original receipt, no second certificate. |
| **Concurrent form responses** | Database job leases serialize workers. If another dispatch is active, API returns `409` with `Retry-After` header; Apps Script retries with exponential backoff (up to 5 attempts). |
| **Invalid email / missing name** | API returns `422` with clear error message. Apps Script throws error visible in Apps Script execution log. |
| **SMTP failures** | Worker marks participant as `failed`, records error, and moves to next recipient. Organizer can retry failed ones via `POST /retry-failed`. |
| **Worker crash mid-send** | Database lease expires after 120 seconds. Background scheduler reclaims the job and resumes from where it stopped. |
| **Rate limiting** | Each API key is limited to 120 requests per minute. Worker inserts 1-second delay between SMTP sends to respect Gmail/SES rate limits. |

---

## Current Architecture of the Auto-Issue Pipeline

```
certificate_system/
├── app/
│   ├── main.py
│   │   ├── POST /api/v1/credentials          ← Receives form trigger
│   │   ├── GET  /api/v1/jobs/{job_id}         ← Polls job status
│   │   ├── _run_email_job()                   ← Background worker
│   │   └── resume_queued_email_jobs()          ← 5-second scheduler poller
│   ├── certificate_generator.py               ← ReportLab PDF + QR code
│   ├── email_service.py                       ← SMTP dispatch + HTML email
│   └── models.py
│       ├── Participant                        ← Created per form response
│       ├── EmailJob                           ← Queued, running, completed
│       ├── IntegrationKey                     ← API key (hashed, revocable)
│       ├── IntegrationEvent                   ← Idempotency receipt
│       └── SendAttempt                        ← Audit trail per send
│
└── integrations/
    └── google-apps-script/
        └── Code.gs                            ← Drop-in Apps Script trigger
```

---

## What's Missing / Can Be Improved

### Currently Working ✅
- [x] Google Form → Apps Script → `/api/v1/credentials` → auto PDF generation → auto email
- [x] Idempotency (duplicate form submissions are safely rejected)
- [x] Exponential backoff retry in Apps Script (5 attempts)
- [x] Background scheduler picks up queued jobs within 5 seconds
- [x] Database lease prevents duplicate worker claims
- [x] Worker crash recovery via expired lease reclaim
- [x] Rate limiting (120 req/min per API key)
- [x] QR code verification on every certificate
- [x] Email open tracking via invisible pixel
- [x] Recipient claim page with PDF download + LinkedIn share

### Can Be Added 🔧
- [ ] **Google Sheets direct URL sync** — organizer pastes sheet URL, backend polls for new rows
- [ ] **Outbound webhook notifications** — POST to organizer's URL on `certificate.issued`, `certificate.claimed`
- [ ] **JSON verification API** — `GET /api/v1/verify/{token}` returning structured JSON (currently HTML only)
- [ ] **Batch API endpoint** — accept multiple recipients in one API call instead of one-at-a-time
- [ ] **Status callback URL** — Apps Script (or Zapier/Make) provides a callback URL, backend POSTs result when certificate is delivered
- [ ] **Organization logo on certificates** — upload logo, auto-placed on PDF

---

## Connecting Other Platforms (Same API)

The `/api/v1/credentials` endpoint works with **any** platform that can send an HTTP POST:

| Platform | How to Connect |
|---|---|
| **Google Forms** | Apps Script trigger (included starter) |
| **Typeform** | Typeform → Webhook → POST to `/api/v1/credentials` |
| **Airtable** | Airtable Automation → "Send webhook" action |
| **Zapier** | Trigger (any app) → Webhooks by Zapier → POST |
| **Make.com** | Trigger (any app) → HTTP module → POST |
| **n8n** | Trigger → HTTP Request node → POST |
| **Power Automate** | Trigger → HTTP action → POST |
| **Eventbrite** | Eventbrite webhook on check-in → POST |
| **Unstop / Devfolio** | Webhook on submission → POST |
| **Custom LMS** | Course completion webhook → POST |

**Common HTTP request for all platforms:**
```http
POST /api/v1/credentials
Content-Type: application/json
X-API-Key: cp_live_REDACTED
Idempotency-Key: source-system:unique-event-id

{
  "name": "Jane Doe",
  "email": "jane@example.com",
  "display_name": "Jane Doe",
  "event_name": "AI Hackathon 2026"
}
```

---

## Environment Variables Required

```bash
# CertifyPro Backend
SECRET_KEY=your-production-secret-key-32chars
DATABASE_URL=sqlite:///./certificates.db        # or postgresql://...
VERIFY_BASE_URL=https://your-domain.com          # Used in QR codes & claim URLs
CORS_ALLOWED_ORIGINS=http://localhost:3000

# Email Dispatch
SENDER_EMAIL=certificates@yourinstitution.edu
APP_PASSWORD=xxxx-xxxx-xxxx-xxxx                 # Gmail App Password or SMTP credential
SENDER_NAME=Certificate Team
```

```bash
# Google Apps Script Properties
CERTIFYPRO_API_BASE=https://your-domain.com
CERTIFYPRO_API_KEY=cp_live_your_api_key_here
```

