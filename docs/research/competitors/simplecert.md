# SimpleCert feature review

**Reviewed:** 2026-10-06  
**Primary source:** [SimpleCert](https://simplecert.net/) and the feature links on that page  
**Integration reference:** [SimpleCert on Zapier](https://zapier.com/apps/simplecert/integrations)  
**Scope:** public marketing and product capability descriptions only; not an independent audit or hands-on evaluation.

## Capabilities advertised on the page

- Custom certificate designs, text, and recipient data fields.
- Upload recipient data and match fields to a certificate template.
- API integrations, a generator API, and listed third-party integrations.
- A Zapier action to add a recipient to a project, including Google Forms and survey integrations.
- Bulk certificate email delivery and recipient download links.
- Stored certificate projects, activity visibility, and individual resend.
- Recipient portal for accessing certificates and LinkedIn sharing.
- Single-batch credits and recurring subscription options.

## Lessons for CertifyPro

1. Make the one-off batch workflow easy to understand, with sensible defaults.
2. Allow custom fields and dependable column mapping rather than silently ignoring useful columns.
3. Keep issued certificates accessible and make safe per-recipient resend straightforward.
4. Track project/batch history so an organizer can see what was imported and sent.
5. Treat API/integration support as a later phase built on durable storage, access control, and retry-safe issuance.

## CertifyPro gap status

The current app can import supported CSV columns, generate PDFs, send them, and expose public claim/verification pages. It now has an idempotent single-recipient issue endpoint, API-key management in the dashboard, and a Google Forms Apps Script starter. It does not yet have a native SimpleCert-style Zapier app, saved project workspaces, arbitrary import fields, or a recipient account portal.
