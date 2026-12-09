# Integrations and automatic issuing

## Goal

Keep the existing organizer workflow intact while allowing an external event to submit one validated recipient and start the same certificate-generation and email-delivery pipeline. Google Forms is the first documented trigger; the connection should use the same public API contract as other integrations rather than a Google-specific backend path.

## Integration status

**Initial v1 backend and Google Apps Script recipe are implemented.** Authenticated organizers can create/list/revoke per-account API keys; a trigger can submit a single recipient to `/api/v1/credentials`; the backend persists an idempotency receipt and a job targeted to that participant. Manual `/send-emails` behavior remains unchanged. The starter trigger is [`integrations/google-apps-script/Code.gs`](../../integrations/google-apps-script/Code.gs).

This is an initial integration surface, not a claim of production-ready universal connectors. Each key is limited to 120 requests per fixed one-minute window. A dispatch already active for the organization returns `409` with `Retry-After`; the connector should retry using the same idempotency key. DB-backed worker leases and Alembic migrations are present, but connector setup and recovery still require staging verification. Keep the documented single-service/single-Uvicorn-worker deployment shape because files and the scheduler are local to that instance.

## Target flow

1. A Google Form response is written to its linked response spreadsheet.
2. An owner-authorized installable Apps Script form-submit trigger validates and maps the configured response fields.
3. The connector sends one event to CertifyPro's `/api/v1/credentials` endpoint with a stable source event ID and a scoped API key.
4. CertifyPro validates the request, stores an idempotency receipt and recipient in one transaction, and creates a job targeted to that recipient only.
5. The endpoint returns an accepted response and job ID. The connector can retry safely with the same event ID after a timeout.
6. The issuer can inspect job status and per-recipient outcome. Failed deliveries are retried through an explicit, auditable action.

## Required backend gates

- Organization-scoped, revocable API credentials. Store only a one-way hash; display the full key once at creation. Never use an organizer's password or browser JWT as an automation credential.
- Versioned request schema with required recipient name/email and optional event label/display name. Reject unknown or malformed input clearly; add custom field mapping in a later schema version.
- Durable unique idempotency key per credential and source event. Replayed submissions return the original receipt and never create a second certificate or email.
- A database-backed dispatch job that targets explicit participant IDs. Existing manual jobs continue to target all pending participants, preserving today's manual behavior.
- Safe organization-level queueing, startup recovery, retry limits, and documented SMTP at-least-once semantics. Return `202 Accepted` only after the receipt and job are durable.
- Authenticated integration management, redacted logs, rate limits, and audit entries for create/revoke/retry actions.

## Connector coverage

The target is one secure API plus signed outbound webhooks, then tested connector recipes for Google Apps Script, Zapier, Make, n8n, and Microsoft Power Automate. This covers many form, CRM, LMS, and spreadsheet triggers without maintaining a separate custom integration for every vendor. Native OAuth applications and vendor-specific marketplace listings are separate projects and should only be added when usage justifies their maintenance.

## Google Forms setup model

Use the included Apps Script starter and an installable spreadsheet form-submit trigger. Create an API key through `POST /api/v1/integration-keys` with an organizer bearer token; the full key is returned once. Add it to Apps Script Project Settings → Script Properties as `CERTIFYPRO_API_KEY`; set `CERTIFYPRO_API_BASE` to the HTTPS CertifyPro origin. Restrict script editor access and do not place secrets in spreadsheet cells or response data. Edit the field-title constants to match the form, then create a trigger for `onFormSubmit` → From spreadsheet → On form submit.

The API endpoints are documented by FastAPI's OpenAPI page at `/docs`. `GET /api/v1/jobs/{job_id}` polls an accepted integration job with the same `X-API-Key`. A `409` means another dispatch is active; the sample retries with the same idempotency key. Do not retry a `4xx` other than `409` without correcting the request.

## Common HTTP request

Zapier, Make, n8n, Power Automate, and custom LMS/CRM workflows can use an HTTP POST action with this contract. Configure the API key as a secret header in the connector; never include it in a URL or mapped form field.

```http
POST /api/v1/credentials
Content-Type: application/json
X-API-Key: cp_live_REDACTED
Idempotency-Key: source-system:stable-response-id

{"name":"Ada Lovelace","email":"ada@example.org","display_name":"Ada Lovelace","event_name":"Foundations course"}
```

The response contains `accepted`, `participant_id`, and `job_id`. The connector should retain its own source event ID and reuse it on retry. Poll `GET /api/v1/jobs/{job_id}` when the source workflow needs to know delivery completion. `401` means the key is missing, invalid, revoked, or its owner is disabled; `409` means another organization dispatch is active; validation errors are `422`.

Official references:

- [Installable Apps Script triggers](https://developers.google.com/apps-script/guides/triggers/installable)
- [Apps Script web apps](https://developers.google.com/apps-script/guides/web)

## Release gate

The current implementation prevents repeated submissions from the same source event from creating another participant/job, scopes jobs to the single submitted participant, rejects revoked keys, and applies a per-key request limit. Before production release, verify restart recovery and connector setup in staging. Before multi-instance deployment, move files to shared object storage and the local scheduler to a separately operated worker/queue service. Use the existing manual CSV preview/import/send path if the integration limitations do not fit the deployment.
