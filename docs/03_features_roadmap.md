# CertifyPro — Features Roadmap

> Broken into phases. Phase 1 makes it shippable. Phase 2 makes it a product. Phase 3 makes it a business.

---

## Phase 1 — Make It Shippable
*Goal: A single organization can use this reliably without it breaking.*

### 1.1 Authentication
- Email + password login for the admin
- JWT-based session tokens
- Single admin user per deployment (for now)
- Protected routes — all API endpoints require a valid token
- Login page on the frontend

**Why first:** Without this, the URL cannot be shared with anyone. It's the gate to everything else.

### 1.2 Async Email Queue
- Move email sending to a background worker (FastAPI BackgroundTasks → then Celery + Redis)
- `/send-emails` returns immediately with a job ID
- New endpoint `/job-status/{job_id}` returns progress: total, sent, failed, remaining
- Frontend polls this endpoint and shows a live progress bar
- Failed emails are queued for retry automatically

**Why critical:** Current sync loop will time out on any real hosting platform above ~20 emails.

### 1.3 Persistent File Storage
- Integrate with Cloudflare R2 (cheapest) or AWS S3 or Supabase Storage
- Generated PDFs are uploaded to object storage, not saved locally
- DB stores the storage URL, not a local filepath
- `/download-certificates` zips from storage, not from disk

**Why critical:** Current filesystem approach means every deploy wipes all generated PDFs.

### 1.4 Fix Deployment
- Fix `render.yaml` — remove broken `frontend/` build step
- Serve the existing built static files correctly
- Add proper health check endpoint
- Document exact deploy steps for Render + Neon Postgres

### 1.5 Environment Validation on Startup
- On app start, check: SENDER_EMAIL set, APP_PASSWORD set, template exists, DB reachable
- Return clear error messages instead of silent failures
- `/health` endpoint returns structured status for each check

---

## Phase 2 — Make It a Product
*Goal: Multiple organizations can use the same platform independently.*

### 2.1 Multi-Tenancy
- `organizations` table: id, name, slug, owner_id, created_at
- Every resource (participants, templates, layouts, certificates) belongs to an organization
- Users can create and switch between organizations
- Organization slug used in verification URLs: `certifypro.com/verify/{org_slug}/{cert_id}`

**Schema additions:**
```
organizations: id, name, slug, logo_url, owner_id, plan, created_at
users: id, email, password_hash, created_at
org_members: user_id, org_id, role (owner/admin/viewer)
events: id, org_id, name, description, date, template_id
certificates: id, event_id, participant_id, verify_token, issued_at, claimed_at
```

### 2.2 User Registration and Onboarding
- Public signup page
- Email verification on registration
- Onboarding wizard: create org → upload template → configure layout → import CSV
- Guided 4-step setup flow (replaces current manual process)

### 2.3 Certificate Verification
- Every certificate gets a unique UUID token at generation time
- QR code printed on the certificate linking to `certifypro.com/verify/{token}`
- Public verification page shows: recipient name, event name, issuer org, date issued
- No login required to verify — it's a public URL
- This makes the certificate trustworthy and unforgeable

### 2.4 Certificate Claim Flow
- Instead of (or in addition to) emailing the PDF directly, email a claim link
- Recipient clicks link → lands on their personal certificate page
- Page shows: their name, event details, certificate preview
- Actions available: Download PDF, Share to LinkedIn, Copy verification URL
- Claim event is recorded in the DB (claimed_at timestamp)
- Issuer can see claim rate in their dashboard

### 2.5 Analytics Dashboard
For each event/batch, the issuer sees:
- Total issued
- Emails delivered vs bounced
- Certificates claimed (%)
- Certificates shared to LinkedIn (%)
- Download count
- Timeline chart of claim activity

### 2.6 Event Management
- Organizers create "Events" (e.g., "Python Workshop - March 2026")
- Each event has its own template, layout, participants, and certificates
- Multiple events under one organization
- Event archive — past events are stored and accessible

### 2.7 Custom Email Templates
- Editable subject line and email body per event
- Rich text editor for email body
- Variable substitution: `{{name}}`, `{{event_name}}`, `{{org_name}}`, `{{claim_link}}`
- Preview before sending

---

## Phase 3 — Make It a Business
*Goal: Growth, retention, and revenue.*

### 3.1 LinkedIn Badge Integration
- One-click "Add to LinkedIn Profile" button on claim page
- Generates LinkedIn's Open Badge format
- Links back to CertifyPro verification page
- This is the biggest virality driver — every LinkedIn share is free marketing

### 3.2 Integrations

**Zapier / Make (no-code)**
- Trigger: New row in Google Sheet → issue certificate
- Trigger: Typeform submission → issue certificate
- Trigger: Airtable record updated → issue certificate

**Direct Webhooks**
- POST a webhook when a certificate is issued
- POST a webhook when a certificate is claimed
- Lets developers build on top of CertifyPro

**REST API**
- Issue a single certificate via API: `POST /api/v1/certificates`
- Get certificate status: `GET /api/v1/certificates/{id}`
- API key per organization
- Rate limited per plan tier

### 3.3 Certificate Programs (Multi-Step Credentials)
- An organization creates a "Program" with multiple modules/courses
- Each module can be marked complete for a participant
- Certificate is issued automatically when all modules are done
- Progress tracking per participant per program
- Use case: bootcamps, corporate training, multi-day workshops

### 3.4 White Label
- Custom domain: `certificates.yourorg.com`
- Remove CertifyPro branding from emails and claim pages
- Custom email sender name and reply-to
- Custom verification page styling
- Premium tier feature

### 3.5 Billing and Subscriptions
- Stripe integration for subscription management
- Plan enforcement: certificate count limits, org limits, feature gates
- Usage dashboard showing current month's certificate count
- Upgrade/downgrade flow
- Invoice history

### 3.6 Team Collaboration
- Invite team members to an organization
- Roles: Owner, Admin (can send), Viewer (can only see status)
- Audit log: who uploaded, who sent, when

### 3.7 Certificate Templates Marketplace
- Pre-designed certificate templates available in-app
- Organizations pick a template and customize colors/fonts
- Removes the barrier of "I don't have a designer"
- Optionally, allow community template submissions

---

## Feature Priority Matrix

| Feature | Impact | Effort | Phase |
|---|---|---|---|
| Auth (login/JWT) | Critical | Low | 1 |
| Async email queue | Critical | Medium | 1 |
| Persistent file storage | Critical | Medium | 1 |
| Fix deployment | Critical | Low | 1 |
| Multi-tenancy | High | High | 2 |
| Certificate verification + QR | High | Medium | 2 |
| Claim flow | High | Medium | 2 |
| Analytics dashboard | Medium | Medium | 2 |
| LinkedIn badge | High | Low | 3 |
| Zapier integration | High | Medium | 3 |
| REST API | Medium | Medium | 3 |
| Certificate programs | Medium | High | 3 |
| White label | Medium | Medium | 3 |
| Billing / Stripe | Critical for revenue | Medium | 3 |
| Template marketplace | Low | High | 3 |
