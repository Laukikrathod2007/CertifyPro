<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="app/static/assets/logo-light-512.png">
  <img src="app/static/assets/logo-dark-512.png" alt="CertifyPro logo" width="110">
</picture>

# CertifyPro

**Certificates anyone can verify.**

Design a certificate once, import your attendee list, and every person gets a PDF with its own QR code by email.
Anyone who scans the code sees, on your page, that it is real.

[**Live site: certifypro.cv**](https://certifypro.cv) · [Watch the trailer](docs/media/CertifyPro_trailer.mp4) · [Runbook](docs/RUNBOOK.md)

<a href="https://certifypro.cv"><img alt="Live" src="https://img.shields.io/badge/live-certifypro.cv-ffc86b?style=for-the-badge&labelColor=0d0b0a"></a>
<a href="https://github.com/Laukikrathod2007/CertifyPro/actions"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Laukikrathod2007/CertifyPro/ci.yml?branch=main&style=for-the-badge&label=CI&labelColor=0d0b0a"></a>
<a href="https://github.com/Laukikrathod2007/CertifyPro/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/Laukikrathod2007/CertifyPro?style=for-the-badge&labelColor=0d0b0a"></a>

<br><br>

<img alt="Python" src="https://img.shields.io/badge/PYTHON-3776AB?style=for-the-badge&logo=python&logoColor=white">
<img alt="FastAPI" src="https://img.shields.io/badge/FASTAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white">
<img alt="React" src="https://img.shields.io/badge/REACT-20232A?style=for-the-badge&logo=react&logoColor=61DAFB">
<img alt="TypeScript" src="https://img.shields.io/badge/TYPESCRIPT-3178C6?style=for-the-badge&logo=typescript&logoColor=white">
<img alt="Vite" src="https://img.shields.io/badge/VITE-646CFF?style=for-the-badge&logo=vite&logoColor=white">
<img alt="PostgreSQL" src="https://img.shields.io/badge/POSTGRESQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white">
<img alt="Render" src="https://img.shields.io/badge/RENDER-000000?style=for-the-badge&logo=render&logoColor=white">

</div>

---

## Trailer

A walkthrough of about two minutes of the whole flow, from requesting an account to revoking a certificate. It has no
narration, and every name in it is fictional.

<video src="https://github.com/Laukikrathod2007/CertifyPro/raw/main/docs/media/CertifyPro_trailer.mp4" poster="docs/media/trailer-thumbnail.png" controls muted width="100%"></video>

If the player does not load, here is a sped-up preview (click it for the full video with music):

[![CertifyPro trailer, sped-up preview](docs/media/trailer-preview.gif)](docs/media/CertifyPro_trailer.mp4)

## How it works

1. **Request access.** Visitors ask for an account on the website. The owner reviews each request and approves it.
2. **Sign up.** The approved person receives a personal, single-use invite link and creates an account.
3. **Design.** Pick a built-in certificate design or upload your own, then drag the name into place on a live preview.
4. **Import.** Bring in the list from a CSV file, a Google Sheet, a Google Form or the API.
5. **Send.** Every recipient gets an email with their PDF attached and a personal claim link.
6. **Verify.** The QR code on each PDF opens a public page that shows whether the certificate is valid, revoked or expired.

## Features

| Area | What you get |
|---|---|
| **Design** | Built-in designs or your own image. Name placement by drag, with font, size and alignment controls. |
| **Import** | CSV or Google Sheet with a dry run that flags duplicates and bad rows before anything is saved. |
| **Automation** | Revocable API keys, with an `Idempotency-Key` header so a retry never issues twice. A Google Forms Apps Script issues one certificate per response. |
| **Send** | Background sending with live progress, retry of failed sends, a daily limit per organization, and four email designs: Midnight, Ivory, Amber and Minimal. |
| **Verify and claim** | A public verify page and a claim page (download, LinkedIn, share) for every certificate. |
| **Control** | Revoke or restore any certificate, or give it an expiry date. |
| **Accounts** | Invite-only. Access requests, approval, personal sign-up links and password reset. See [docs/ACCOUNTS.md](docs/ACCOUNTS.md). |

## Built with

| Part | Technology |
|---|---|
| Server | Python 3.11, FastAPI, SQLAlchemy, Alembic, ReportLab |
| Dashboard | React, TypeScript, Vite (built into `app/static`) |
| Website | Static pages in `app/static/landing` |
| Database | PostgreSQL on Neon (SQLite when developing) |
| Files | S3-compatible object storage on Neon (a local folder when developing) |
| Email | Brevo, with Resend or Gmail SMTP as fallbacks |
| Hosting | Render, deployed from the `main` branch once CI passes |

## Run it on your computer

Copy `.env.example` to `.env` and fill in the values, then:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd frontend; npm ci; npm run build; cd ..
python -m uvicorn app.main:app --port 8002
```

Open http://127.0.0.1:8002, or double-click `start_dashboard.bat`.
Run the tests with `python -m pytest`.

## Project layout

```
app/          FastAPI server, certificate and email code, storage, public pages
frontend/     React dashboard source (builds into app/static)
migrations/   Alembic database migrations
integrations/ Google Apps Script for Google Forms
scripts/      Backup, restore and account maintenance scripts
tests/        Automated tests
docs/         Runbook, setup, accounts, deployment, integrations
```

## Documentation

| If you want to | Read |
|---|---|
| Run and look after the live service | [docs/RUNBOOK.md](docs/RUNBOOK.md) |
| Finish the one-time setup steps | [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) |
| Understand accounts, access requests and password reset | [docs/ACCOUNTS.md](docs/ACCOUNTS.md) |
| Deploy or change configuration | [docs/deployment_guide.md](docs/deployment_guide.md) |
| Restore a backup | [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md) and the runbook |
| Use the API and Google Forms | [docs/integrations/README.md](docs/integrations/README.md) |

Older planning notes and session summaries are in [docs/archive](docs/archive) and the other folders under `docs/`.
They describe how the project was built, not how it works today.

## Author

Built and run by [Laukik Rathod](https://github.com/Laukikrathod2007).
