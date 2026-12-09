# CertifyPro — Master Build Plan

> The complete roadmap from internal tool to real SaaS product.
> Every milestone is something you built, understand, and can explain.

---

## How to Read This

Each milestone has:
- **What you build** — the actual feature
- **What you learn** — the real skill/concept behind it
- **Resume line** — exactly how to describe it

Build in order. Each milestone depends on the previous one.

---

## Milestone 0 — Quick Wins (Current Codebase)
*Estimated time: 1–2 hours*
*Status: Ready to build*

These require almost no new code. They fix real problems and prove you understand the existing system.

### 0.1 — Preview Final PDF Button
Add a "Preview PDF" button that opens the actual generated certificate in a new tab before sending.

**What you learn:** How the frontend communicates with FastAPI endpoints. How to use an existing API endpoint from the UI.

**Resume line:** *Improved UX by adding real-time PDF preview before bulk dispatch, eliminating layout errors post-send.*

### 0.2 — Duplicate Email Guard
Before inserting a participant from CSV, check if that email already exists. Skip and count duplicates.

**What you learn:** SQLAlchemy query filtering, defensive data validation, idempotent API design.

**Resume line:** *Implemented idempotent CSV ingestion with duplicate detection to prevent double-sending.*

### 0.3 — Individual Certificate Download from Table
Add a download icon per row in the participants table. Links to the existing `/generated/{filename}` endpoint.

**What you learn:** Dynamic DOM generation in vanilla JS, how table data maps to API endpoints.

**Resume line:** *Added per-recipient certificate download with direct file serving via FastAPI static file routes.*

---

## Milestone 1 — Make It Reliable
*Estimated time: 1–2 days*
*These are the changes that make it production-grade.*

### 1.1 — Async Email Queue with Live Progress
Move email sending to a background task. Return a job ID immediately. Frontend polls for progress.

**What you build:**
- `BackgroundTasks` in FastAPI for non-blocking email dispatch
- In-memory job store (`dict`) tracking sent/failed/total per job
- `GET /job/{job_id}` polling endpoint
- Frontend progress bar that updates every 2 seconds

**What you learn:**
- Async vs sync request handling — why blocking a web server is bad
- Background task pattern in web APIs
- Polling vs WebSockets (and when to use each)
- How HTTP long-running operations should be designed

**Resume line:** *Refactored synchronous bulk email dispatch to async background task pattern using FastAPI BackgroundTasks, with real-time job progress polling — eliminated request timeouts on batches of 200+ recipients.*

### 1.2 — QR Code Verification
Every certificate gets a unique token. A QR code is printed on the PDF. Scanning it opens a public verification page.

**What you build:**
- `verify_token` UUID column in the DB (migration via existing init_db pattern)
- `qrcode` library integration in `certificate_generator.py`
- `GET /verify/{token}` — public HTML page showing certificate details
- QR drawn in bottom corner of every generated PDF

**What you learn:**
- UUID generation and its role in security (why not use sequential IDs for public URLs)
- How to add a Python library and use it in an existing module
- SQLAlchemy schema migrations without Alembic
- What "verifiable credentials" means and why it matters

**Resume line:** *Implemented certificate verification system with UUID tokens and QR codes embedded in PDFs, enabling instant authenticity checks via public verification endpoint.*

### 1.3 — Fix Deployment (Render + Neon)
Get the app fully deployed and publicly accessible.

**What you build:**
- Fix `render.yaml` (remove broken frontend build step)
- Connect Neon PostgreSQL as the production database
- Set environment variables on Render
- Test full flow on live URL

**What you learn:**
- PaaS deployment (Render)
- Managed PostgreSQL (Neon) vs SQLite — why you switch for production
- Environment variables — what they are, why credentials must never be in code
- The difference between dev and prod environments

**Resume line:** *Deployed FastAPI application to Render with Neon PostgreSQL, migrating from SQLite for production persistence. Managed environment configuration for secure credential handling.*

---

## Milestone 2 — Make It a Product
*Estimated time: 1–2 weeks*
*This is where it becomes something you can show to users.*

### 2.1 — Built-in Template Library
Pre-designed certificate templates bundled with the app. User picks one or uploads their own.

**What you build:**
- `app/builtin_templates/` folder with 5–8 PNG templates
- `GET /builtin-templates` — list available templates with metadata
- `POST /builtin-templates/{id}/use` — activate a built-in template
- Template picker modal in the frontend

**What you learn:**
- Static asset serving in FastAPI
- How to design a dual-source system (built-in + user upload) with a single active state
- Frontend modal design and state management
- File I/O in Python (copying files, path management with pathlib)

**Resume line:** *Built a dual-source template system supporting both bundled professional templates and custom user uploads, with a visual picker UI and zero changes to the PDF generation pipeline.*

### 2.2 — Multi-field Certificates (Event Name, Date, Role)
Beyond just the name — print event details on the certificate dynamically from CSV columns.

**What you build:**
- Extended `layout.json` schema with `extra_fields` array
- CSV column mapping: `Event`, `Date`, `Role` columns auto-detected
- `certificate_generator.py` renders additional text fields
- Canvas editor shows draggable nodes for each extra field

**What you learn:**
- Backward-compatible schema design (adding features without breaking existing data)
- Variadic rendering — how to render N fields from a dynamic config
- The difference between fixed and configurable data structures

**Resume line:** *Extended certificate layout system to support configurable multi-field rendering (name, event, date, role) via extended JSON schema, maintaining backward compatibility with existing layouts.*

### 2.3 — Authentication (JWT Login)
A login page. Admin email + password. JWT token stored in localStorage. All API routes protected.

**What you build:**
- `users` table (email, hashed password)
- `POST /auth/login` — validates credentials, returns JWT
- `POST /auth/register` — creates first admin user
- JWT middleware on all protected routes (using `python-jose`)
- Login page in the frontend
- Token stored in localStorage, sent as `Authorization: Bearer` header

**What you learn:**
- Password hashing with bcrypt — why you never store plain text passwords
- JWT structure — header, payload, signature — what each part does
- Stateless authentication — why the server doesn't need to store sessions
- Protected routes — middleware pattern in FastAPI (Depends)
- localStorage for client-side token storage

**Resume line:** *Implemented JWT-based authentication with bcrypt password hashing, protecting all API endpoints via FastAPI dependency injection middleware.*

### 2.4 — Multi-tenancy (Organizations + Events)
Multiple organizations can use the same platform. Each org has its own templates, participants, and certificates.

**What you build:**
- `organizations` table
- `events` table — each batch of certificates belongs to an event
- All participants and certificates scoped to an event + org
- Org switcher in the sidebar
- Event creation flow: name, date, description

**What you learn:**
- Multi-tenancy design patterns — row-level isolation vs schema isolation
- Foreign key relationships and cascading deletes
- How to scope queries in SQLAlchemy (`.filter_by(org_id=...)`)
- Data isolation — why one user's data must never appear to another

**Resume line:** *Architected multi-tenant data model with organization and event scoping, implementing row-level isolation across all database queries to ensure complete data separation between tenants.*

---

## Milestone 3 — Make It a Business
*Estimated time: 2–4 weeks*
*This is what you put on a product demo.*

### 3.1 — Certificate Claim Flow
Recipients get a claim link instead of (or alongside) a PDF. They visit a page, see their certificate, download it, share it.

**What you build:**
- Claim page: `GET /claim/{token}` — personalized page for each recipient
- Shows: name, event, issuer, date, PDF preview, download button
- "Share to LinkedIn" button (LinkedIn share URL with certificate URL)
- `claimed_at` timestamp recorded when page is visited
- Claim rate analytics visible to the issuer

**What you learn:**
- Token-based personalized pages (common in email verification, password reset, invite links)
- How LinkedIn sharing works (Open Graph meta tags + LinkedIn share URL format)
- Server-side rendered HTML responses in FastAPI (Jinja2 templates)
- Event tracking — recording user actions for analytics

**Resume line:** *Built recipient-facing certificate claim flow with personalized landing pages, LinkedIn share integration, and claim tracking — converting passive PDF recipients into active credential holders.*

### 3.2 — Analytics Dashboard
Per-event stats: how many certificates issued, claimed, downloaded, shared.

**What you build:**
- `certificate_events` table for tracking: issued, claimed, downloaded, shared
- `GET /analytics/{event_id}` — returns aggregated stats
- Analytics panel in the dashboard with charts (Chart.js)

**What you learn:**
- Event sourcing basics — recording what happened, not just current state
- SQL aggregation (GROUP BY, COUNT, date truncation)
- Chart.js for data visualization
- The difference between operational data and analytical data

**Resume line:** *Implemented event-driven analytics pipeline tracking certificate lifecycle (issued → claimed → shared), with a Chart.js dashboard giving issuers real-time engagement metrics.*

### 3.3 — Billing with Stripe
Paid plans enforced. Free tier limited. Upgrade/downgrade flow.

**What you build:**
- Stripe Checkout integration
- `plan` field on `organizations` table
- Certificate count limits enforced per plan
- Webhook handler for Stripe events (payment success, subscription cancelled)
- Billing page in the dashboard

**What you learn:**
- Stripe Checkout — the simplest way to accept payments
- Webhooks — how Stripe tells your server about events asynchronously
- Webhook signature verification — why you must validate Stripe webhook calls
- Subscription state machines — active, past_due, cancelled
- Feature gating — how to restrict features by plan

**Resume line:** *Integrated Stripe subscription billing with webhook-driven plan enforcement, implementing feature gating and usage limits across Free/Starter/Pro tiers.*

### 3.4 — REST API + API Keys
Let developers issue certificates programmatically. `POST /api/v1/certificates` with an API key.

**What you build:**
- `api_keys` table — hashed keys scoped to organizations
- API key generation page in dashboard
- `POST /api/v1/certificates` — issue a single certificate via API
- Rate limiting per key
- API documentation page (FastAPI's built-in Swagger already handles this)

**What you learn:**
- API key authentication vs JWT (stateless lookup vs signed token)
- Key hashing — why you store a hash of the API key, not the key itself (same reason as passwords)
- Rate limiting concepts
- How to design a developer-facing API (versioning, consistent error shapes)
- FastAPI's automatic OpenAPI/Swagger documentation

**Resume line:** *Designed and implemented a developer API with hashed API key authentication, rate limiting, and auto-generated OpenAPI documentation — enabling programmatic certificate issuance for third-party integrations.*

---

## The Full Tech Stack You'll Know After This

| Layer | Technology | What It Teaches |
|---|---|---|
| Backend framework | FastAPI | Modern Python async web APIs |
| Database ORM | SQLAlchemy | Relational DB modeling, migrations |
| Database (prod) | PostgreSQL (Neon) | Production DB, SQL |
| PDF generation | ReportLab | Programmatic document rendering |
| Background tasks | FastAPI BackgroundTasks → Celery | Async job processing |
| Authentication | JWT + bcrypt | Secure auth design |
| Payments | Stripe | Real payment integration |
| File storage | Cloudflare R2 / S3 | Object storage, cloud files |
| Frontend | Vanilla JS → React (optional) | DOM manipulation, state management |
| Deployment | Render + Neon | PaaS deployment, env management |
| QR/Verification | qrcode lib | External library integration |

---

## What You Can Say in an Interview

**"Tell me about a project you built."**

> I built CertifyPro, a full-stack SaaS platform for bulk certificate generation and automated delivery. Starting from a single-tenant FastAPI tool, I scaled it to a multi-tenant platform with JWT auth, async email dispatch using background tasks, QR-based certificate verification, Stripe billing, and a recipient claim flow with LinkedIn integration. The system can issue and deliver hundreds of personalized PDF certificates in under a minute. I own the entire stack — Python backend, vanilla JS frontend, PostgreSQL on Neon, deployed on Render.

**"What was the hardest technical problem?"**

> The email sending was synchronous and blocked the HTTP request — 200 emails meant a 4-minute blocked thread that would time out on any real server. I refactored it to a background task pattern: the endpoint returns a job ID immediately, a background worker processes the queue, and the frontend polls a `/job/{id}` endpoint every 2 seconds to show live progress. That's a pattern I'd use again — it's how Stripe handles webhooks, how GitHub handles CI runs.

**"How did you handle multi-tenancy?"**

> Row-level isolation in PostgreSQL. Every table has an `org_id` foreign key. Every query is scoped to the authenticated org. I chose row-level over schema-per-tenant because the scale doesn't warrant separate schemas and it's simpler to manage migrations. If we ever needed strict isolation guarantees, I'd revisit schema-per-tenant or RLS policies.

---

## Build Order Summary

```
Week 1:  Milestone 0 (quick wins) + Milestone 1.1 (async email) + 1.2 (QR verify)
Week 2:  Milestone 1.3 (deploy) + Milestone 2.1 (templates) + 2.2 (multi-field)
Week 3:  Milestone 2.3 (auth) + 2.4 (multi-tenancy)
Week 4+: Milestone 3.1 (claim flow) + 3.2 (analytics) + 3.3 (billing) + 3.4 (API)
```

Start today. Milestone 0 is 30 lines of code.
