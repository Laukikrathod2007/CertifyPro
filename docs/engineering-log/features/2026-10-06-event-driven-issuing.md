# Engineering log: event-driven issuing foundation

**Date:** 2026-10-06  
**Status:** Initial API and Google Apps Script starter implemented; production hardening remains.

## User goal

When an eligible person submits an external form, create their certificate and distribute it automatically, while keeping the existing organizer CSV workflow unchanged.

## Change

- Added owner-managed API key create/list/revoke endpoints. Plaintext secrets are returned only at creation; database stores SHA-256 hashes and a short display prefix.
- Added `POST /api/v1/credentials`, authenticated with `X-API-Key` and requiring `Idempotency-Key` for the source event. The receipt, participant, and target job are committed together.
- Added target participant IDs to dispatch jobs. Integration jobs only process the submitted participant; manual jobs with no target retain their existing all-pending behavior.
- Added integration job polling with the same API key.
- Added a Google Apps Script `onFormSubmit` sample with configurable field names, stable sheet-and-row idempotency key, bounded retry/backoff, and Script Properties for secrets.
- Added an authenticated dashboard section to create, reveal once, list, and revoke keys; it includes the endpoint and Google Forms/no-code setup guidance.
- Added a fixed-path download route for the public Apps Script starter so setup does not require finding repository files.
- Added an additive database column migration; new integration tables are created from SQLAlchemy metadata.

## Reliability boundary

- Existing one-active-dispatch-per-organization behavior is preserved. A concurrent trigger gets `409` with `Retry-After`; it must retry with the same idempotency key.
- DB uniqueness protects replayed source IDs for the same key. Multi-instance race-safe queue claiming is not implemented; production must use the documented single-worker constraint until a distributed worker lease is in place.
- API keys have a fixed per-key limit of 120 requests per fixed one-minute window. Key expiration, outbound status webhooks, and vendor marketplace integrations remain follow-up work.
- SMTP delivery remains at-least-once across a crash after SMTP accepts the message but before the database commit.

## Verification

- Python AST parsing, inline JavaScript syntax parsing, and `git diff --check` are run for this change.
- No application runtime or test suite has been run in this step.
