# CertifyPro — Build Diary

> Every decision, every change, every concept — logged as we build.
> Use this to write LinkedIn posts, blog posts, or explain the project in interviews.

---

## Entry 1 — The Foundation (Session Start)

**Date:** September 2026
**What existed:** A working single-tenant certificate generation tool. Upload PNG template, position name via drag-and-drop canvas, upload CSV, click send. ReportLab generates PDFs, Gmail SMTP sends them.

**What was broken:**
- Email sending was synchronous — blocked the HTTP request for minutes, timed out on large batches
- No duplicate guard — same CSV uploaded twice = everyone gets two emails
- No verification — a PDF could be faked by anyone in Canva
- No authentication — anyone with the URL had full admin access
- Generated PDFs stored on filesystem — wiped on every deployment

**The decision:** Don't rebuild. Extend. The core engine (ratio-based PDF rendering, CSV pipeline) is solid. Build product layers on top of it.

---

## Entry 2 — Async Email Dispatch (Milestone 1.1)

**The problem:**
HTTP is a request-response protocol. The client sends a request, waits, gets a response. If the server takes 4 minutes to respond, the connection times out. Most hosting platforms (Render, Heroku, Railway) have a 30-second request timeout. Sending 200 emails in a for loop = guaranteed timeout.

**The pattern: Background Task + Polling**

```
Before:
POST /send-emails → [loop 200 emails × 1 sec each = 200 sec] → response
Client waits 200 seconds → timeout → error

After:
POST /send-emails → create job → return {job_id} immediately (< 100ms)
Background thread: loop 200 emails independently
Client: polls GET /job/{job_id} every 2 seconds
Client sees: "47 sent · 3 failed · 150 remaining"
```

**What was added:**
- `_jobs` dict in `main.py` — in-memory job state store
- `_new_job()` — creates a job entry, returns UUID job_id
- `_run_email_job()` — the background worker function
- `GET /job/{job_id}` — polling endpoint
- FastAPI's `BackgroundTasks` — adds the worker to a thread pool after response is sent
- Frontend progress bar — polls every 2 seconds, renders live stats

**Why in-memory and not Redis:**
In-memory is simpler and sufficient for single-instance deployment. The tradeoff: job state disappears on server restart. For production at scale, replace `_jobs` dict with a Redis hash. Same interface, persistent state.

**Concept learned:** Async processing, background tasks, polling pattern, HTTP timeout constraints.

**Post angle:** "I fixed a 4-minute HTTP timeout by refactoring to async background tasks — here's the pattern"

---

## Entry 3 — Duplicate Guard (Milestone 0.2)

**The problem:**
Idempotency — doing the same operation twice should have the same result as doing it once. Uploading a CSV twice was not idempotent — it doubled every participant and sent everyone two emails.

**The fix:**
Before inserting any participant row, query for existing email:
```python
existing = db.query(models.Participant).filter(
    models.Participant.email == email_val
).first()
if existing:
    skipped += 1
    continue
```

**Concept learned:** Idempotency — one of the most important API design principles. Stripe uses idempotency keys on every payment API call for the same reason.

**Post angle:** "Idempotency: why your APIs need to handle duplicate requests gracefully"

---

## Entry 4 — QR Verification System (Milestone 1.2)

**The problem:**
A PDF certificate has zero trust value. Anyone can open Canva, copy the design, type any name, claim they have a certificate. There's no way to prove it's real.

**The solution: UUID Token + QR Code + Public Verification Page**

Every certificate gets a randomly generated UUID stored in the database. This UUID is encoded into a QR code printed on the PDF. Anyone who scans the QR lands on a public verification page that shows the real data from the database.

**Why UUID is secure:**
UUID v4 has 122 bits of randomness = 2^122 possible values ≈ 5 × 10^36.
If you tried 1 billion guesses per second it would take longer than the age of the universe to find a valid token by brute force. This is called security through unpredictability.

**What changed:**

*database.py* — migration adds `verify_token VARCHAR(36)` column, backfills existing rows

*models.py* — `verify_token` field added to Participant model

*certificate_generator.py* — `_make_qr_bytes()` and `_draw_qr_on_canvas()` functions, `render_certificate_pdf_bytes()` accepts optional `verify_token`

*main.py* — participant creation assigns `uuid.uuid4()`, `GET /verify/{token}` public route added, `VERIFY_BASE_URL` env var controls domain

**.env** — `VERIFY_BASE_URL=http://localhost:8002`

**The trust model:**
```
Certificate PDF → QR code → URL → your database → real details
                                        ↑
                              only you control this
```

The PDF can be copied. The database cannot be edited by the certificate holder. Source of truth = database.

**Concept learned:** Token-based verification, UUID security, public vs authenticated endpoints, environment-based configuration.

**Post angle:** "How I added tamper-proof certificate verification using UUIDs and QR codes"

---

## Entry 4 — Verification System: Implementation Detail

**Files changed:** `database.py`, `models.py`, `certificate_generator.py`, `main.py`, `.env`
**New dependency:** `qrcode[pil]` (Pillow was already installed)
**New env var:** `VERIFY_BASE_URL`

### Step-by-step what happened

**Step 1 — database.py migration**

Added to `init_db()`:
```python
if "verify_token" not in existing_cols:
    conn.execute(text("ALTER TABLE participants ADD COLUMN verify_token VARCHAR(36)"))
    conn.execute(text(
        "UPDATE participants SET verify_token = lower(hex(randomblob(16))) "
        "WHERE verify_token IS NULL"
    ))
```
Why `randomblob(16)` for backfill and not `uuid4()`:
Python's `uuid.uuid4()` isn't available in raw SQLite. `randomblob(16)` gives 16 random bytes → hex-encoded = 32 chars. Unique and unguessable. New participants going forward use proper UUID4 from Python.

**Step 2 — models.py**
```python
verify_token = Column(String(36), unique=True, nullable=True, index=True)
```
`unique=True` — no two participants can share a token. `index=True` — fast lookup by token on the verify route. `nullable=True` — existing rows before migration are null until backfilled.

**Step 3 — certificate_generator.py**

Two new functions:
- `_make_qr_image_bytes(url)` — generates QR as PNG bytes in memory using BytesIO. Never touches disk.
- `_draw_qr_on_canvas(c, verify_url, img_width, img_height)` — draws QR in bottom-right corner at 8% of page width, adds "Scan to verify" label. Wrapped in try/except — if QR fails, PDF generation continues without it. Never crash the certificate for a non-critical feature.

`render_certificate_pdf_bytes()` gets new param `verify_token=None`. If provided, builds URL and calls `_draw_qr_on_canvas`. If None, no QR — backward compatible.

`generate_certificate()` gets new param `verify_token=None`. Passes it through to renderer.

**Step 4 — main.py**

Participant creation now assigns token:
```python
verify_token=str(uuid.uuid4())
```

Background email worker passes token to generator:
```python
pdf_path = generate_certificate(
    name=name, email=email,
    display_name=display_name,
    verify_token=participant.verify_token,
)
```

New route:
```python
@app.get("/verify/{token}")
def verify_certificate(token: str, db: Session = Depends(get_db)):
```
Returns HTML directly (HTMLResponse) — not JSON. Why HTML? This page is for humans scanning a QR code, not for API clients. It includes Open Graph meta tags so LinkedIn/WhatsApp previews show the certificate details when the link is shared.

**Step 5 — .env**
```
VERIFY_BASE_URL=http://localhost:8002
```
In production: `VERIFY_BASE_URL=https://certifypro.com`
This is the environment-based configuration pattern — behavior changes per environment without code changes.

### Test results
All 5 automated tests passed:
- DB migration: 2 rows backfilled correctly
- UUID format: 100 unique tokens, zero collisions
- QR generation: 480 bytes PNG in memory
- PDF with QR: 4619 bytes, QR positioned in bottom-right
- Verify route HTML: both success and not-found responses correct

### What the user experiences
1. Scan QR on certificate → browser opens
2. If valid: green "Certificate Verified" badge, holder's name, issue date, status, download button
3. If invalid/fake: red "Certificate Not Found" page
4. Open Graph tags: sharing the verify link on LinkedIn shows a preview card

**Post angle:** "Building a certificate verification system from scratch — UUIDs, QR codes, and public verification pages"

---

## Entry 5 — Deployment Preparation

**What was done:**
- Created `requirements.txt` with 12 pinned dependencies (not the full system pip freeze)
- Fixed `render.yaml` — removed broken `cd frontend && npm install && npm run build` step that referenced a non-existent directory
- Added `VERIFY_BASE_URL` and `DATABASE_URL` env vars to render.yaml
- Added `region: singapore` — lower latency for Indian users
- Created `.env.example` — safe template for credentials, committed to git
- Updated `.gitignore` — added test files, OS files, IDE files

**Why pin exact versions in requirements.txt:**
`fastapi==0.109.0` not `fastapi>=0.109.0`. If a new FastAPI version ships with a breaking change, your production deploy doesn't silently break. Reproducible builds = predictable deployments.

**Why not use pip freeze directly:**
pip freeze on a dev machine outputs every package ever installed — 200+ packages. The server would install TensorFlow, LangChain, and Chromadb just to run a certificate tool. Build time: 15 minutes. Our requirements.txt: 12 packages. Build time: 45 seconds.

**The DATABASE_URL pattern:**
```python
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}")
```
This is the environment-based configuration pattern. Same code, different behavior per environment:
- Local: no DATABASE_URL set → uses SQLite file
- Production: DATABASE_URL set to Neon → uses PostgreSQL
- No code changes needed

**Concept: 12-factor app methodology**
One of the core principles: store config in the environment, not in code.
Credentials, URLs, feature flags — all come from env vars.
This is why you never hardcode `gmail.com` or database paths in source code.

**Post angle:** "Deploying a FastAPI app to Render — what I learned about production configuration"

---

## Entry 6 — Claim Page + LinkedIn Integration + Email Upgrade

**Files changed:** `main.py`, `models.py`, `database.py`, `email_service.py`
**New routes:** `GET /claim/{token}`
**New DB columns:** `claimed_at`

### The difference between /claim and /verify

Two different audiences, two different pages built on the same token:

```
/claim/{token}  → For the RECIPIENT
                  "Congratulations! Here's your certificate."
                  Download PDF · Add to LinkedIn Profile · Share link
                  Records claimed_at on first visit

/verify/{token} → For THIRD PARTIES (employers, institutions)
                  "Is this certificate real?"
                  Shows certificate details, valid/revoked/expired status
                  No personal actions, just confirmation
```

Same token. Different purpose. This is a common pattern — Stripe uses the same payment ID for both the payer's receipt and the merchant's confirmation.

### LinkedIn "Add to Profile" vs "Share"

Two distinct LinkedIn actions, both on the claim page:

**Add to LinkedIn Profile** — uses LinkedIn's certification deep-link URL:
```
https://www.linkedin.com/profile/add?startTask=CERTIFICATION_NAME
  &name=Python Bootcamp
  &organizationName=CertifyPro
  &issueYear=2026&issueMonth=9
  &certUrl=https://certifypro.com/verify/{token}
  &certId={token[:8]}
```
Opens LinkedIn's "Add certification" form with everything prefilled.
Recipient clicks Add, certificate appears on their profile in 10 seconds.

**Share on LinkedIn** — uses LinkedIn's share URL:
```
https://www.linkedin.com/sharing/share-offsite/?url={verify_url}
```
Opens a LinkedIn post composer with the verify URL. LinkedIn reads the Open Graph tags to generate a preview card.

### claimed_at tracking

When a recipient visits /claim/{token} for the first time:
```python
if not participant.claimed_at:
    participant.claimed_at = datetime.utcnow()
    db.commit()
```
First visit only — idempotent. This gives the issuer a claim rate metric:
"78 certificates sent, 61 claimed (78%), 12 added to LinkedIn."

### Email upgrade

`send_certificate_email()` now accepts `claim_url` parameter.
When provided, the email includes a prominent purple gradient button:
"🎓 View & Share Your Certificate"

Recipients see this button before the PDF attachment. Higher engagement —
clicking the button is easier than opening an attachment.

The plain-text fallback still includes the claim URL as a regular link.

**Concept learned:** Progressive enhancement — the email works without the claim URL (plain text fallback), but is significantly better with it.

**Post angle:** "Building a recipient claim page — the difference between sending a PDF and issuing a shareable credential"

---

## Entry 7 — Email Open Tracking + Analytics Dashboard

**Files changed:** `main.py`, `models.py`, `database.py`, `email_service.py`, `index.html`
**New routes:** `GET /analytics`, `GET /track/open/{token}`
**New DB columns:** `email_opened_at`

### The tracking pixel pattern

A 1×1 transparent PNG is embedded in every outgoing HTML email as an `<img>` tag:
```html
<img src="https://certifypro.com/track/open/{token}" width="1" height="1"
     style="display:none;" alt="" />
```

When the recipient's email client renders the email and loads images, it makes a GET request to our server. We record `email_opened_at = now()` for that participant — first open only (idempotent).

The pixel itself is a pre-computed bytes constant — no disk read needed per request:
```python
_TRACKING_PIXEL = b'\x89PNG\r\n...'  # 67 bytes, 1x1 transparent PNG
```

**Why not 404 on invalid tokens:**
The pixel route always returns the PNG, even for unknown tokens. Returning 404 would leak information — an attacker could enumerate tokens by checking which ones return 404 vs 200. Always return the image.

**Limitation:** Apple Mail Privacy Protection pre-fetches all images. This means Apple Mail users appear as "opened" even if they didn't read the email. This is a known industry limitation — Mailchimp, SendGrid, everyone deals with it. It means open rates are an upper bound, not exact. Still useful for directional insight.

### The analytics funnel

Three-stage funnel per batch:
```
Sent (200) → Email Opened (147, 73%) → Certificate Claimed (89, 44%)
```

The `/analytics` endpoint returns both a summary and a per-event breakdown. When issuers tag batches with `event_name` (e.g. "Python Bootcamp Sept 2026"), they can compare engagement across events.

**Critical FastAPI lesson learned:** Route order matters.
`/analytics` was defined after `/claim/{token}`. FastAPI matched `/analytics` as a claim page with token="analytics" → 404. Fixed by moving `/analytics` before all dynamic `/{token}` routes.

This is a real gotcha in path-based routing. The rule: always define specific static routes before dynamic ones.

### What issuers see on the dashboard

Analytics panel shows three progress bars:
- 📨 Sent — purple bar, base metric
- 👁 Email Opened — violet bar, % of sent
- 🎓 Certificate Claimed — green bar, % of sent

Plus rate badges: "Open rate: 73%" · "Claim rate: 44%" · "3 revoked" (if any)

Per-event breakdown below: each event shows its own mini-funnel.
Refreshes every 30 seconds automatically.

**Post angle:** "How I built email open tracking without any third-party service — just a 1x1 PNG and a database column"

---

## Entry 9 — Multi-tenancy: Organizations (Milestone 2.4)

**Files changed:** `main.py`, `models.py`, `database.py`
**New model:** `Organization`
**New routes:** `POST /organizations`, `GET /organizations/me`, `PUT /organizations/me`
**New DB columns:** `org_id` on `participants`

### What multi-tenancy means here

Row-level isolation. Every participant row has an `org_id` foreign key. Every query filters by `org_id`. Two organizations on the same platform never see each other's data.

```
Without multi-tenancy:          With multi-tenancy:
SELECT * FROM participants      SELECT * FROM participants
                                WHERE org_id = current_user.org_id
```

Forgetting the WHERE clause is a data leak. FastAPI's dependency injection mitigates this — `current_user` is always in scope, making it natural to scope queries.

### The Organization model

```python
class Organization(Base):
    id, name, slug, logo_url, website, owner_id, created_at
```

`slug` is URL-safe identifier appearing in public verify URLs.
`owner_id` links to the User who created it — one user, one org (for now).

### The data isolation pattern

```python
@app.get("/status")
def get_status(db, current_user = Depends(get_current_user)):
    org = current_user.organization
    query = db.query(models.Participant)
    if org:
        query = query.filter(models.Participant.org_id == org.id)
    return query.all()
```

Same pattern applied to: `/status`, `/analytics`, `/generate-certificates` (on insert).

### Org name on the verify page

When a participant has `org_id` set, the verification page shows:
```
Issued By: TechClub PICT
```
Instead of just "CertifyPro". This is what makes the certificate feel like it came from a specific issuer, not a generic tool.

### The route ordering bug (important lesson)

`/analytics` was defined after `/claim/{token}`. FastAPI matched `GET /analytics` as a claim page with `token="analytics"` → 404.

**Rule:** Always define specific static routes before dynamic `/{param}` routes.

This is not FastAPI-specific — it's how all path-based routing works (Express.js, Flask, Django URLs). The router tries routes in order and returns the first match.

### Frontend: org setup prompt

After login, `checkOrgSetup()` calls `/organizations/me`. If no org exists, a floating banner prompts the user to name their organization. One input, one button, done. The org name immediately appears in the header badge replacing the email.

### 12 tests all passed
- Auth check with generated token
- No org state detected
- Org creation with slug
- Second org rejected
- Org update via PUT
- Analytics scoped to org
- Status scoped to org
- Verify/claim pages still public
- 401 without token
- Org name visible on verify page

**Concepts learned:**
- Row-level multi-tenancy vs schema-per-tenant
- Data isolation via query scoping
- Route ordering in path-based routers
- SQLAlchemy relationship loading (owner → organization)

**Post angle:** "Row-level multi-tenancy in FastAPI — how one WHERE clause separates every customer's data"

---

## Progress Summary (as of Session End)

### What's built and working

| Feature | Status | Milestone |
|---|---|---|
| Ratio-based PDF generation | ✅ | Foundation |
| CSV bulk ingestion | ✅ | Foundation |
| Duplicate email guard | ✅ | 0.2 |
| Individual PDF download | ✅ | 0.3 |
| Preview PDF button | ✅ | 0.1 |
| Async email dispatch + progress bar | ✅ | 1.1 |
| QR code verification | ✅ | 1.2 |
| Certificate revocation | ✅ | 1.2+ |
| Certificate expiry dates | ✅ | 1.2+ |
| Verify page (valid/revoked/expired) | ✅ | 1.2 |
| Claim page + LinkedIn share | ✅ | 3.1 early |
| Email open tracking (pixel) | ✅ | Analytics |
| Analytics dashboard (funnel) | ✅ | 3.2 early |
| JWT authentication | ✅ | 2.3 |
| Bcrypt password hashing | ✅ | 2.3 |
| Setup-required first-run flow | ✅ | 2.3 |
| Organization model | ✅ | 2.4 |
| Row-level multi-tenancy | ✅ | 2.4 |
| Org name on verify page | ✅ | 2.4 |

### What you learned (real concepts, not buzzwords)

- **Background tasks + polling** — why HTTP can't block for 4 minutes
- **UUID security** — why 2^122 makes brute force impossible
- **Schema migrations without Alembic** — ALTER TABLE + backfill pattern
- **Token-based verification** — source of truth is DB, PDF is just a representation
- **Route ordering** — static routes before dynamic in path-based routers
- **bcrypt** — why password hashing is intentionally slow
- **JWT structure** — header.payload.signature, stateless auth
- **FastAPI Depends** — dependency injection for route protection
- **Row-level isolation** — the WHERE clause that separates every tenant's data
- **Idempotency** — doing the same operation twice = same result as once
- **Open Graph tags** — why LinkedIn shows a rich preview when you share a link
- **Tracking pixel** — how every email platform tracks opens with a 1x1 PNG

### What's next (Milestone 3.1+)

- Built-in certificate template library
- Stripe billing + plan enforcement
- Developer REST API with API keys
- Scheduled email sending
- Apple/Google Wallet pass generation

---

*Build diary continues with each new feature.*

**Files changed:** `main.py`, `models.py`, `app/auth.py` (new), `index.html`
**New routes:** `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `GET /auth/setup-required`
**New file:** `app/auth.py` — all auth logic isolated in one module

### What changed and why

**Before:** Anyone with the URL had full admin access. Couldn't share with anyone.
**After:** Every admin route requires `Authorization: Bearer <token>`. Public routes (verify, claim, track, health) remain open.

### The bcrypt concept

Never store plain passwords. `bcrypt("password123")` → `"$2b$12$xyz..."`.
One-way function — cannot be reversed. On login, hash the input and compare hashes.
bcrypt is deliberately slow (cost factor 12 = 4096 rounds) — brute-force takes years, not seconds.

### The JWT structure

```
eyJhbGciOiJIUzI1NiJ9   ← header (base64): {"alg":"HS256","typ":"JWT"}
.eyJzdWIiOiJ1c2VyQGV4YW1wbGUuY29tIiwiZXhwIjoxNzM0NTY3ODkwfQ==  ← payload (base64): {"sub":"user@...","exp":...}
.HMAC_SHA256(header+"."+payload, SECRET_KEY)  ← signature
```

Server never stores tokens. Any server with `SECRET_KEY` can verify any token.
Stateless auth — scales horizontally without shared session storage.

### Route protection pattern

FastAPI dependency injection:
```python
def get_current_user(credentials = Depends(bearer_scheme), db = Depends(get_db)):
    email = decode_token(credentials.credentials)
    user = db.query(User).filter_by(email=email).first()
    if not user: raise HTTPException(401)
    return user

@app.get("/status")
def get_status(current_user = Depends(get_current_user)):
    # Only runs if token is valid
    ...
```

FastAPI runs `get_current_user()` before the route handler. If token is missing/invalid/expired → 401. If valid → route receives the User object.

### Public vs protected split

**Protected (requires token):** `/status`, `/layout`, `/upload-template`, `/generate-certificates`, `/send-emails`, `/participants`, `/analytics`, `/preview`, `/debug-info`, and all management routes

**Public (no auth):** `/verify/{token}`, `/claim/{token}`, `/track/open/{token}`, `/health`, `/auth/*`, `/generated/{filename}` (recipients download their PDFs via claim page)

### Setup-required flow

On first visit, `GET /auth/setup-required` returns `{"setup_required": true}`.
Frontend shows registration form instead of login form.
After first admin is registered, setup is locked — subsequent calls return false.
This is the zero-friction first-run experience.

### 13 auth tests all passed
- Setup required detection
- Registration (first user succeeds, second fails)
- Login (correct creds succeed, wrong creds return 401 with same error message — prevents user enumeration)
- `/auth/me` validates token, returns user info
- Protected routes return 401 without token
- Public routes remain accessible without token

**Post angle:** "Building stateless JWT auth in FastAPI from scratch — bcrypt, tokens, and protected routes explained"

---

*More entries will be added as each feature is built.*
