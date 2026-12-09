# Production and product roadmap

This roadmap is organized by release gates. A competitor checklist is not a substitute for security, usability, or reliability evidence.

## Release 1 — Safe, understandable batch issuing

- [x] Preview CSV rows, duplicates, invalid rows, and ignored fields before import.
- [x] Require a deliberate confirmation before importing the selected file.
- [ ] Add row-specific correction guidance and downloadable invalid-row report.
- [ ] Add custom column mapping and dynamic credential fields.
- [ ] Add preview of rendered certificates for representative rows before sending.
- [ ] Add saved campaign/batch history, resend, correction, and a change audit trail.

**Gate:** a user can preview the exact values, correct bad rows, safely repeat an import, and see the outcome for every recipient.

## Release 2 — Production reliability

- [x] Replace ad hoc startup schema changes with versioned Alembic migrations and a compatibility baseline for existing databases. Staging upgrade verification remains.
- [ ] Configure private persistent object storage and migrate existing local PDFs/templates with checksums and rollback guidance.
- [x] Add DB-backed worker claims and expiring leases so processes can safely claim queue work; a separate durable queue service and staging recovery verification remain.
- [ ] Persist a dispatch outcome per recipient, define retry limits, and document SMTP at-least-once behavior.
- [ ] Add structured, redacted logs, correlation IDs, backup/restore, retention, and incident runbooks.
- [ ] Add application/security tests and exercise them in CI; add a staged restart/redeploy recovery exercise.

**Gate:** deploy/restart does not lose data or queue progress; recovery, imports, isolation, and access control pass repeatable checks.

## Release 3 — Portable credentials and recipient care

- [ ] Design a versioned credential model separate from PDF rendering.
- [ ] Implement Open Badges 3.0 or another selected interoperability standard with conformance validation.
- [ ] Build accessible, branded, multilingual recipient pages and reliable download/sharing.
- [ ] Add recipient correction requests and an auditable issuer decision flow.

**Gate:** an external compatible verifier accepts the exported credential; recipients can understand status and request a correction.

## Release 4 — Integrations and teams

- [x] Add initial versioned single-recipient API, organization-scoped/revocable API keys, and a Google Forms/Sheets Apps Script starter. Production hardening remains.
- [ ] Add webhook deliveries with signatures, idempotency, retry policy, and replay protection.
- [ ] Add integrations after an outbox/queue prevents duplicate issuance on retries; external jobs must target explicit participants and never sweep unrelated pending records.
- [ ] Verify the Google Apps Script setup in staging and publish tested Zapier, Make, n8n, and Power Automate recipes using the common API contract.
- [ ] Add organization members, least-privilege roles, invitations, and organization-scoped templates, sender settings, and campaigns.
- [ ] Add usage metering and billing only after tenant isolation and audit history are established.

**Gate:** two organizations cannot read or modify each other's resources; integration retries do not duplicate certificates.

Implementation contract and Google Forms trigger notes: [`docs/integrations/README.md`](../integrations/README.md). The inbound event API and starter are implemented; outbound event webhooks and native marketplace applications remain planned.

## Logging layout

- Competitor source reviews: `docs/research/competitors/`
- Implementation entries: `docs/engineering-log/features/`
- Release gates and status: `docs/roadmap/`
- Do not store recipient PII, tokens, SMTP credentials, or raw CSV contents in repository logs. Runtime logs should use the deployment log service with structured, redacted fields.
