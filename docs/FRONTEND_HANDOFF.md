  # CertifyPro — Frontend Architectural Handoff & Integration Contract

  This document provides the complete backend integration guide, API contract, rendering constraints, and architectural roadmap for building CertifyPro's production frontend (interactive, 3D scroll-driven storytelling and high-throughput dashboard inspired by Sertifier, streamlined for event and college organizers).

  ---

  ## 1. Actual System & Backend Endpoints (Current Implementation)

  ### Core Stack & Architecture
  * **Backend Framework:** FastAPI (Python 3.11+) with ASGI lifespan event hooks.
  * **Database & ORM:** SQLAlchemy 2.0 with **SQLite** for local development and **PostgreSQL** for production environments, managed via **Alembic** migrations.
  * **Queue & Task Worker:** Database-backed job queue model (`EmailJob`) utilizing database row leases to serialize concurrent workers, executed via FastAPI's `BackgroundTasks` with leased status recovery on worker crashes.
  * **Data Persistence (`CERTIFYPRO_DATA_DIR`):** Persistent directory mount housing `/templates`, `/generated`, `layout.json`, and database artifacts.

  ---

  ### Active API Endpoints Reference

  #### Authentication & Setup
  | Method | Route | Auth | Payload | Response / Status |
  |---|---|---|---|---|
  | `GET` | `/auth/setup-required` | None | None | `{ "setup_required": bool }` |
  | `POST` | `/auth/register` | None | `{ "email": str, "password": str, "full_name": str }` | `200 OK` → `{ "access_token": str, "token_type": "bearer", "user": { ... } }` |
  | `POST` | `/auth/login` | None | `{ "email": str, "password": str }` | `200 OK` → `{ "access_token": str, "token_type": "bearer", "user": { ... } }` |
  | `GET` | `/auth/me` | Bearer | None | `200 OK` → `{ "id": int, "email": str, "full_name": str, "organization": { ... } }` |

  #### Organizations & Tenancy
  | Method | Route | Auth | Payload | Response / Status |
  |---|---|---|---|---|
  | `GET` | `/organizations/me` | Bearer | None | `{ "organization": { "id": int, "name": str, "slug": str, "website": str }, "setup_required": bool }` |
  | `POST` | `/organizations` | Bearer | `{ "name": str, "slug"?: str, "website"?: str }` | `200 OK` → Created Org (returns `400` if org already exists) |
  | `PUT` | `/organizations/me` | Bearer | `{ "name"?: str, "slug"?: str, "website"?: str }` | `200 OK` → Updated Org (validates slug uniqueness) |

  #### Template Studio & Built-in Designs
  | Method | Route | Auth | Payload | Response / Status |
  |---|---|---|---|---|
  | `GET` | `/builtin-templates` | Bearer | None | Array of `{ "id": str, "name": str, "category": str, "preview_url": str }` |
  | `GET` | `/builtin-templates/{id}/preview` | Bearer | None | `image/png` binary thumbnail stream |
  | `POST` | `/builtin-templates/{id}/use` | Bearer | None | `{ "status": "ok", "template_set": true }` |
  | `POST` | `/upload-template` | Bearer | Multipart `file: UploadFile` | `{ "status": "ok", "filename": str, "dimensions": [w, h] }` |
  | `GET` | `/template-preview` | Bearer | None | `image/png` current base template stream |
  | `DELETE` | `/template` | Bearer | None | `{ "status": "ok", "message": "Template removed" }` |

  #### Coordinate & Layout Definition
  | Method | Route | Auth | Payload | Description |
  |---|---|---|---|---|
  | `GET` | `/layout` | Bearer | None | Fetches active layout dictionary with float ratios |
  | `POST` | `/layout` | Bearer | Layout schema *(see below)* | Validates ratios & hex colors; auto-regenerates existing certs |
  | `GET` | `/preview` | Bearer | Query params: `?name=Jane+Doe` | Returns live rendered vector `application/pdf` |
  | `POST` | `/preview-live` | Bearer | `{ "name": str, "layout": {...} }` | Instant preview render without persisting layout |

  ```json
  // POST /layout Payload Format
  {
    "version": 2,
    "name_x": 0.5,
    "name_y": 0.48,
    "font_size": 0.047,
    "font_family": "Helvetica-Bold",
    "color": "#1A1A1A",
    "max_width": 0.75,
    "extra_fields": [
      {
        "id": "certificate_title",
        "label": "Event Name",
        "visible": true,
        "x": 0.5,
        "y": 0.38,
        "font_size": 0.024,
        "font_family": "Helvetica-Bold",
        "color": "#4338CA",
        "max_width": 0.8
      },
      {
        "id": "issue_date",
        "label": "Date Issued",
        "visible": true,
        "x": 0.25,
        "y": 0.78,
        "font_size": 0.016,
        "font_family": "Helvetica",
        "color": "#64748B",
        "max_width": 0.3
      }
    ]
  }
  ```

  #### CSV Ingestion, Generation & Email Dispatch
  | Method | Route | Auth | Payload | Description |
  |---|---|---|---|---|
  | `POST` | `/preview-import` | Bearer | Multipart `file: .csv` | Dry-run validation parsing headers, sample rows, syntax errors |
  | `POST` | `/generate-certificates` | Bearer | Multipart `file: .csv` | Commits participants and generates vector PDFs immediately |
  | `POST` | `/generate-pending` | Bearer | None | Generates certificates for participants lacking PDF files |
  | `POST` | `/send-emails` | Bearer | `{ "subject"?: str, "body"?: str, "participant_ids"?: int[] }` | Spawns background worker; returns `{ "job_id": str }` |
  | `GET` | `/job/{job_id}` | Bearer | None | Polling endpoint for dispatch progress & errors |
  | `GET` | `/download-certificates` | Bearer | None | Streams ZIP archive of all generated PDFs |
  | `DELETE`| `/participants` | Bearer | None | Purges participant table and wipes disk artifacts |

  #### Public Verification & Recipient Claims (Zero-Auth Endpoints)
  | Method | Route | Response |
  |---|---|---|
  | `GET` | `/verify/{verify_token}` | Returns responsive HTML page confirming authenticity, issue date, revoked status, and issuer credentials |
  | `GET` | `/claim/{verify_token}` | Interactive recipient portal: direct PDF download, PNG export, and pre-formatted **Add to LinkedIn Profile** button |
  | `GET` | `/certificate/{token}/download` | Direct attachment stream of the recipient's verified PDF |
  | `GET` | `/track/open/{verify_token}` | Invisible 1x1 transparent PNG pixel tracking recipient email opens |

  ---

  ## 2. Pipeline Mechanics & Real Constraints

  ### Canvas Coordinate System
  * **Relative Ratio System (0.0 to 1.0):** Canvas coordinates are stored strictly as float percentages relative to the template's dimensions.
    * `x = 0.5` represents center alignment horizontally.
    * `y = 0.5` represents center alignment vertically.
    * `font_size = 0.047` scales text size proportionally with template canvas height.
  * **Canvas Resolution Standard:** Default high-resolution templates are designed at **1920 × 1357 px** (landscape certificate aspect ratio ~ 1.415:1). The ReportLab PDF generator translates these ratios to vector points matching the template image's intrinsic aspect ratio at 72 DPI points per inch.

  ### CSV Intake & Deduplication Rules
  * **Header Matching:** Case-insensitive normalization. Accepted column aliases:
    * Name: `name`, `full name`, `recipient`, `participant name`
    * Email: `email`, `e-mail`, `email address`
    * Optional: `event`, `date`, `role`
  * **Deduplication:**
    1. **Batch deduplication:** Duplicate emails within the same CSV upload are detected in-memory; only the first occurrence is ingested.
    2. **Database deduplication:** If an email already exists in the organization's participant registry, the row is marked as `skipped` without throwing an error.

  ### ReportLab Vector Engine
  * **Supported Core Fonts:** `Helvetica`, `Helvetica-Bold`, `Times-Roman`, `Times-Bold`, `Courier`, `Courier-Bold`.
  * **Auto-Shrink Constraint:** If a participant's name exceeds `max_width * page_width`, the PDF renderer reduces font size dynamically in 1pt decrements down to a 10pt minimum before truncating.
  * **Automated QR Code Placement:**
    * Uses ReportLab + `qrcode[pil]`.
    * Renders a 7% relative-width QR code in the bottom corner encoding `https://<VERIFY_BASE_URL>/verify/<verify_token>`.

  ### Email Dispatch & Rate Limits
  * **Worker Queue:** In-memory + persistent database lease lock.
  * **Throughput:** Configured with a default latency of 150ms–300ms between SMTP transmissions to prevent SMTP host rate limits (Google Workspace / AWS SES limits).
  * **Retry Strategy:** Max 3 retries per failed recipient with exponential backoff before logging `failed`.

  ---

  ## 3. Real Event Organizer Use Case & Workflow

  ```mermaid
  flowchart TD
      A["Event Ends (e.g. Hackathon, Fest)"] --> B["Step 1: Organizer Login & Org Setup"]
      B --> C["Step 2: Template Selection (Built-in or Upload)"]
      C --> D["Step 3: Interactive Canvas Positioning & PDF Preview"]
      D --> E["Step 4: CSV Upload & Dry-Run Preview (/preview-import)"]
      E -->|Errors Found| E1["Fix CSV / Review Excluded Rows"]
      E1 --> E
      E -->|Valid| F["Step 5: Bulk PDF Generation (/generate-certificates)"]
      F --> G["Step 6: Trigger Dispatch (/send-emails)"]
      G --> H["Step 7: Real-Time Polling (/job/{job_id})"]
      H --> I["Step 8: Recipients Receive Email with QR Code"]
      I --> J["Step 9: Recipient Claims & Adds to LinkedIn (/claim/{token})"]
      I --> K["Step 10: Employer / Third-Party Verifies (/verify/{token})"]
  ```

  ### Typical Failure Modes & Backend Handling
  1. **Bad CSV Encoding / Formatting:**
    * `/preview-import` catches malformed CSVs, returning `400 Bad Request` with exact row numbers and missing columns.
  2. **Invalid Email Address:**
    * Invalid email syntaxes are flagged in the import preview as `invalid: true` with error messages (e.g., `Missing @ domain`).
  3. **SMTP Connection Timeout:**
    * If SMTP credentials fail or rate limits are reached, the background task records the failure in `models.EmailJob.last_error`, updates status to `failed`, and marks affected participants for single-click retry (`POST /retry-failed`).

  ---

  ## 4. Roadmap & Upcoming Features (Frontend Architecture Strategy)

  To ensure the production frontend handles upcoming platform upgrades without structural rewrites:

  ```
  src/
  ├── features/
  │   ├── studio/              # Canvas, template switcher, draggable nodes
  │   ├── recipients/          # CSV intake, table, inline preview & row actions
  │   ├── queue/               # Real-time dispatch visualizer, job tracker
  │   ├── verification/        # Public verify & recipient claim pages
  │   └── integrations/        # API keys, Google Forms / webhook connectors
  ```

  ### Upcoming Extensions to Design For:
  1. **Multi-Attribute Canvas Nodes:** Support for draggable secondary text fields (`event_name`, `issue_date`, `certificate_id`, `custom_badge`). The backend schema already supports `layout.extra_fields`.
  2. **Multi-Event Workspaces:** Organization accounts will soon partition participants by `event_id`. Keep table components scoped to an active event filter.
  3. **White-Label Custom Domains:** Public verification URLs will support custom CNAME routing (e.g. `verify.collegefest.edu/verify/{token}`).
  4. **Outbound Webhooks:** Webhook triggers on participant certificate claim, view, and PDF download.

  ---

  ## 5. Recommended Frontend Contracts & JSON Payloads

  ### 1. Batch Dispatch Trigger (`POST /send-emails`)
  ```json
  // Request
  {
    "subject": "Your Certificate of Completion for AI Hackathon 2026",
    "body": "Hi {name},\n\nCongratulations on participating in AI Hackathon 2026! Attached is your official verified credential.\n\nBest regards,\nOrganizing Committee"
  }

  // Response (HTTP 200 OK)
  {
    "job_id": "8f8b66e3-2e0f-48d6-9812-321a6039535f",
    "status": "queued",
    "total": 450
  }
  ```

  ### 2. Task Progress Poll (`GET /job/{job_id}`)
  ```json
  // Response (HTTP 200 OK)
  {
    "job_id": "8f8b66e3-2e0f-48d6-9812-321a6039535f",
    "status": "running",
    "done": false,
    "total": 450,
    "sent": 245,
    "failed": 2,
    "skipped": 0,
    "last_error": null
  }
  ```

  ### 3. Public Verification Context (Data Layer on `/verify/{token}`)
  ```json
  {
    "certificate": {
      "verify_token": "e4b37fc9-42b4-4b47-9753-f72535071192",
      "recipient_name": "Laukik Rathod",
      "event_name": "National AI Hackathon 2026",
      "issuer_name": "Acme Academy",
      "issuer_website": "https://acme.org",
      "issued_at": "2026-11-13T10:00:00Z",
      "is_valid": true,
      "is_revoked": false,
      "expires_at": null,
      "pdf_download_url": "/certificate/e4b37fc9-42b4-4b47-9753-f72535071192/download"
    }
  }
  ```

  ### 4. Recipient LinkedIn Share URL Formulation
  To trigger LinkedIn's "Add to Profile" modal directly from the frontend claim interface:
  ```typescript
  export function buildLinkedInCertUrl(cert: {
    name: string;
    orgName: string;
    issueYear: number;
    issueMonth: number;
    certId: string;
    verifyUrl: string;
  }): string {
    const params = new URLSearchParams({
      startTask: "CERTIFICATION_NAME",
      name: cert.name,
      organizationName: cert.orgName,
      issueYear: cert.issueYear.toString(),
      issueMonth: cert.issueMonth.toString(),
      certUrl: cert.verifyUrl,
      certId: cert.certId,
    });
    return `https://www.linkedin.com/profile/add?${params.toString()}`;
  }
  ```

  ### 5. Multi-Document & Failover Delivery Schemas
  The backend now natively supports generalized multi-attribute bulk document generation (certificates, internship letters, badges, tickets) and delivery failover harnesses:

  #### Recipient Status Lifecycle:
  * `pending`: Ingested, waiting for generation or dispatch.
  * `sent`: Successfully delivered to primary email.
  * `dispatched_to_backup`: Primary email bounced or failed; successfully delivered to designated `backup_email` (team lead / friend).
  * `generated_offline`: Participant has no email; PDF generated with QR and ready for physical or link distribution (`/claim/{token}`).
  * `failed`: Both primary and backup attempts failed or fatal rendering error.

  #### Batch Ingestion Schema (`POST /api/v1/credentials/batch`):
  ```json
  {
    "participants": [
      {
        "name": "Jane Doe",
        "email": "jane.primary@gmail.com",
        "backup_email": "teamlead@company.com",
        "document_type": "internship_letter",
        "attributes": {
          "certificate_title": "Summer AI Internship",
          "stipend": "$2,500/month",
          "mentor": "Dr. Smith",
          "issue_date": "2026-11-15"
        }
      },
      {
        "name": "Offline Participant",
        "email": null,
        "document_type": "conference_badge",
        "attributes": { "tier": "VIP Speaker", "table": "A-12" }
      }
    ],
    "auto_generate": true,
    "auto_dispatch": false
  }
  ```

  ---

  ## 6. Local Development & Integration Testing Setup

  To run the backend locally while developing the frontend:

  ```bash
  cd certificate_system

  # 1. Activate your virtual environment and install dependencies
  pip install -r requirements.txt

  # 2. Configure local environment variables (.env)
  cat <<EOF > .env
  ENVIRONMENT=development
  SECRET_KEY=dev-secret-key-change-in-production-32chars
  DATABASE_URL=sqlite:///./certificates.db
  VERIFY_BASE_URL=http://localhost:8000
  CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:5173
  EOF

  # 3. Start the FastAPI ASGI server with hot-reload
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
  ```

  * Swagger API documentation and playground: **`http://localhost:8000/docs`**
  * Interactive schema documentation (Redoc): **`http://localhost:8000/redoc`**

