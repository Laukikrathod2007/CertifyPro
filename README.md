# CertifyPro

Certificates anyone can verify. Design a certificate once, import your attendee list, and every person gets a PDF
with its own QR code by email. Anyone who scans the QR code sees, on your page, that it is real.

Live at **https://certifypro.cv**. Built and run by Laukik Rathod.

## What it does
- **Design:** pick a built-in design or upload your own, and place the name by dragging it on a live preview.
- **Import:** CSV or Google Sheet, with a dry run that flags duplicates and bad rows before anything is created.
- **Send:** background sending with progress, retry of failures, a daily limit per organization, and four email
  designs (Midnight, Ivory, Amber, Minimal) to choose from.
- **Verify and claim:** every certificate has a public verify page and a claim page (download, LinkedIn, share).
  Certificates can be revoked or given an expiry.
- **Accounts:** invite-only. Visitors request access on the website, the owner approves, and the person receives a
  personal single-use sign-up link. See [docs/ACCOUNTS.md](docs/ACCOUNTS.md).
- **Automation:** revocable API keys and a Google Forms starter issue one certificate per form response.

## How it is built
| Part | Technology |
|---|---|
| Server | Python 3.11, FastAPI, SQLAlchemy, Alembic, ReportLab |
| Dashboard | React, TypeScript, Vite (built into `app/static`) |
| Website | Static pages in `app/static/landing` (source in the separate CertifyPro_Landing project) |
| Database | PostgreSQL on Neon (SQLite locally) |
| Files | S3-compatible object storage on Neon (local folder when developing) |
| Email | Brevo, with Resend or Gmail SMTP as fallbacks |
| Hosting | Render, deployed automatically from the `main` branch once CI passes |

## Run it on your computer
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
python -m uvicorn app.main:app --port 8002
```
Then open http://127.0.0.1:8002 (or double-click `start_dashboard.bat`). Copy `.env.example` to `.env` first.
Run the tests with `python -m pytest`.

## Documentation
| If you want to | Read |
|---|---|
| Run and look after the live service | [docs/RUNBOOK.md](docs/RUNBOOK.md) |
| Finish the one-time setup steps | [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) |
| Understand accounts, access requests and password reset | [docs/ACCOUNTS.md](docs/ACCOUNTS.md) |
| Deploy or change configuration | [docs/deployment_guide.md](docs/deployment_guide.md) |
| Restore a backup | [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md) and the runbook |
| Use the API and Google Forms | [docs/integrations/README.md](docs/integrations/README.md) |

Older planning notes and session summaries are kept in [docs/archive](docs/archive) and the other folders under `docs/`.
They describe how the project was built, not how it works today.
