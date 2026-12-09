# Local release checks

**Date:** 2026-10-06  
**Scope:** Isolated local checks for the production-readiness changes. No production secrets or external mail providers were used.

## Results

- Parsed all 12 Python application and migration files with Python's AST parser.
- Applied Alembic head to a new temporary SQLite database and confirmed the application imports against it.
- Copied the workspace SQLite database to a temporary directory, upgraded the copy through the compatibility migration, and confirmed user, participant, and job row counts were preserved. The workspace database was not migrated or modified by this check.
- Started the application against an isolated temporary SQLite database and confirmed `GET /ready` returned HTTP 200 with database and storage checks ready.
- Parsed the separate Render staging Blueprint and verified its service/database references and private database allowlist.
- `git diff --check` reported no whitespace errors. Git emitted line-ending conversion warnings for files in the existing working tree.

## Limits

These are local checks only. They do not confirm PostgreSQL-specific DDL or concurrency, production secrets, SMTP delivery, public HTTPS links, Render deployment, backup/restore, or restart recovery during real email delivery. Those require a provisioned staging environment and controlled mailboxes; see [`docs/deployment_guide.md`](../../deployment_guide.md).
