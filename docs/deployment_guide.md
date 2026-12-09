# Production deployment guide

This guide describes the production configuration currently supported by CertifyPro. A deploy is not complete until the staging checks below pass against a PostgreSQL database and the actual SMTP provider.

## Supported deployment shape

- One web service process (`uvicorn --workers 1`) with the database-backed email job scheduler and up to two local worker threads.
- PostgreSQL for application data and job state. SQLite is for local development only.
- Persistent mounted storage for uploaded certificate templates, layout state, and generated PDFs. The current file paths are local; multiple service instances cannot safely share independently mounted disks.
- SMTP over implicit TLS or STARTTLS. Gmail is the default transport, but `SMTP_HOST`, `SMTP_PORT`, `SMTP_USE_SSL`, and `SMTP_USE_STARTTLS` allow a compatible authenticated SMTP provider.
- HTTPS `VERIFY_BASE_URL` for links embedded in certificates and email.

This is a small single-instance production shape, not a horizontally scalable architecture. Object storage, a separately operated queue, and delivery provider failover remain roadmap work.

## Required settings

Configure secrets in the hosting provider rather than committing them:

| Setting | Purpose |
| --- | --- |
| `ENVIRONMENT=production` | Enables production startup checks. |
| `DATABASE_URL` | PostgreSQL URL with provider-required TLS options. |
| `SECRET_KEY` | Random JWT signing key, at least 32 characters. Rotating it invalidates active sessions. |
| `SENDER_EMAIL`, `APP_PASSWORD` | SMTP authentication and sender address. |
| `VERIFY_BASE_URL` | Public HTTPS origin, with no trailing slash, used for QR, claim, and tracking links. |
| `CERTIFYPRO_DATA_DIR` | Writable persistent volume mount for templates, layout, and generated PDFs. |
| `BOOTSTRAP_ADMIN_TOKEN` | Separate one-time registration secret for initial account setup. Remove or rotate after setup. |

SMTP settings default to Gmail implicit TLS on port 465. For a different provider, set its host/port and exactly one encrypted transport mode. Example STARTTLS configuration: `SMTP_USE_SSL=false`, `SMTP_USE_STARTTLS=true`, `SMTP_PORT=587`. SMTP username defaults to `SENDER_EMAIL` and can be overridden with optional `SMTP_USERNAME`; password uses `APP_PASSWORD`.

## Render configuration

`render.yaml` configures a paid Starter web service, one persistent disk, the `/ready` health check, one Uvicorn worker, and the Alembic pre-deploy command. It intentionally does not provision a database. Create a managed PostgreSQL database and set its private connection URL as `DATABASE_URL` before deploying. Set all required secrets and the final HTTPS service URL in the Render dashboard.

The disk is attached to the web service only. Keep the single service instance until uploads and generated PDFs move to shared object storage. Disk snapshots/backups and PostgreSQL backups must be configured in the provider and restore-tested separately.

### Staging Blueprint

[`deploy/staging/render.yaml`](../deploy/staging/render.yaml) defines a separate one-instance staging service, persistent disk, and private PostgreSQL database. In Render, create a Blueprint from this file using its custom Blueprint path, review the resources and current price before deployment, then add `VERIFY_BASE_URL`, `SENDER_EMAIL`, `APP_PASSWORD`, and `BOOTSTRAP_ADMIN_TOKEN` through Render's secure settings. Use a controlled SMTP account and mailbox. Render documents that Free services cannot attach persistent disks or send SMTP traffic on ports 25/465/587, and Free PostgreSQL expires after 30 days; this staging configuration therefore uses paid resources. [Render Free plan limits](https://render.com/docs/free), [Blueprint setup](https://render.com/docs/infrastructure-as-code), [compute plans](https://render.com/docs/compute-plans).

The blueprint is prepared but not provisioned from this workspace. Provisioning creates billable resources in the connected Render account, which is not connected here. Confirm the exact recurring cost in Render's deployment review before selecting Deploy.

## Schema changes

For a new or existing database, apply migrations before starting the new application version:

```powershell
alembic upgrade head
```

Render uses `preDeployCommand` for the same operation. The app verifies that the database revision matches the packaged migration head at startup and refuses to serve on a schema mismatch. Take a provider backup before applying a migration to production. The initial compatibility migration is intentionally irreversible; recovery is through a tested database backup, not an automatic downgrade.

## First deployment and staging gate

1. Create PostgreSQL, configure required secrets, and deploy to a private/staging service first.
2. Confirm `/ready` returns HTTP 200 and reports database and storage ready. `/health` is a liveness endpoint, not a complete production readiness check.
3. Register the first administrator using the bootstrap token, then remove/rotate that token. Sign in and create the organization.
4. Upload a representative template, configure layout, and import a small synthetic CSV. Verify generated PDFs and public HTTPS verification/claim links.
5. Send to controlled mailboxes using the production SMTP provider. Confirm delivery, job progress, failures, and recipient status.
6. Restart/redeploy while a job is queued and while a job is active. Confirm persisted state is recovered and check for duplicate mail. SMTP is at-least-once when a process dies after the provider accepts mail but before the database records success.
7. Verify backup creation and restore into an isolated database and storage volume. Keep evidence and the recovery steps in the deployment runbook.
8. Only then promote the same tested configuration to the production service.

## Operational limits and incident response

- Keep one web instance and one Uvicorn worker; local files and the in-process scheduler are not safe for independent replicas.
- A worker lease expires after five minutes. A long provider stall can lead to a reclaimed job and duplicate delivery; provider-side idempotency is not available in generic SMTP.
- Do not log recipient lists, CSV contents, API keys, passwords, or verification tokens. Restrict provider log access and configure alerting for failed deploys, `/ready` failures, SMTP errors, disk use, and database capacity.
- If a migration or release fails, stop promotion, preserve logs without secrets, restore the latest verified database/storage backup if needed, and redeploy the prior application image only when its schema compatibility is confirmed.

## Before calling the service production-ready

The repository contains deploy configuration, but there is no configured production database, secret set, SMTP account, domain, provider backup policy, or staging result in this workspace. The release gate is therefore still open until an operator completes and records the staging procedure above.
