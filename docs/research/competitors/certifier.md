# Certifier feature review

**Reviewed:** 2026-10-06  
**Primary source:** [Certifier Features](https://certifier.io/features)  
**Integration references:** [Certifier integrations](https://certifier.io/integrations), [API and integrations](https://certifier.io/features/api-and-integrations)  
**Scope:** public marketing and product capability descriptions only; not an independent audit or hands-on evaluation.

## Capabilities advertised on the page

- Visual design editor, uploaded branding, print-ready PDF, and a template catalog.
- Spreadsheet bulk issuance with dynamic recipient attributes.
- Issued-credential management, corrections, expiration controls, and group/data filters.
- Bulk distribution, customizable sender details, and visual email-building tools.
- Shareable credential pages, social sharing, and recipient wallet experience.
- Delivery and engagement analytics, credential history, and reporting.
- API and integrations, automated workflows, and credential verification endpoints.
- The integration catalog advertises native Google Forms/Sheets, LMS and spreadsheet connections, plus Zapier, Make, Pipedream, API, and outbound webhooks.
- Account access controls and hosted credential pages.

## Lessons for CertifyPro

1. Let issuers map spreadsheet columns to credential fields and inspect rendered sample rows before sending.
2. Provide a campaign/group boundary so data, template, sender settings, and history can be reused together.
3. Make correction and resend actions visible and auditable.
4. Keep delivery, opens, downloads, shares, and verification as distinct metrics.
5. Add integrations after idempotent issuance and tenant ownership are reliable.

## CertifyPro gap status

The existing product supports CSV name/email imports, a name layout editor, bulk SMTP dispatch, PDF and token verification, and revoke/expiry controls. CertifyPro now has a first-party event API, a Google Apps Script starter, and dashboard API-key management. It does not yet have native marketplace apps, outbound webhooks, arbitrary credential fields, recipient wallets, or team permissions.
