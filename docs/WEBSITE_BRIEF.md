# CertifyPro: product brief for the marketing website

Everything below comes from the current code and docs. The "Do not claim" section lists things the app can't do yet, so the site doesn't promise them.

---

## 1. One-line summary

CertifyPro lets organizers design a certificate once, import a list of people, and send every person a personalized PDF certificate by email. Each certificate has a QR code that anyone can scan to check that it's real.

**Short taglines to choose from:**
- Certificates for every attendee, sent in minutes.
- Design once. Send to hundreds. Verifiable forever.
- Bulk certificates with built-in verification.

---

## 2. The problem

Organizations that run events, workshops, courses and training need to issue certificates. Today they usually:
- design in Canva and email PDFs one by one, which takes hours for a few hundred people
- use mail merge, which breaks on duplicates, bad emails and typos in names
- pay for tools like Certifier, which are expensive for small organizers
- skip verification, so anyone can fake a certificate in an image editor

## 3. Who it's for

| Audience | Typical use |
|---|---|
| College departments and student clubs | Fests, workshops, seminars, 50–500 people per event |
| Hackathon and event organizers | One big batch right after the event |
| Bootcamps and training institutes | Course completion, recurring batches |
| Corporate L&D teams | Internal training, onboarding completion |
| Online educators | Course completion certificates |
| NGOs | Volunteer appreciation, training completion |

---

## 4. How it works (the main page flow)

1. **Pick a template.** Use one of 6 built-in designs or upload your own PNG/JPG (up to 10 MB, 1920×1357 recommended).
2. **Place the name.** Drag the name onto the design. Set font, size, color and max width. Long names shrink to fit automatically.
3. **Import people.** Upload a CSV. CertifyPro shows a dry-run preview first, with counts of ready, duplicate and invalid rows.
4. **Generate.** Every person gets a sharp vector PDF with a unique QR code.
5. **Send.** Emails go out in the background with the PDF attached and a personal claim link. Progress shows live, and failed sends can be retried.
6. **Verify and share.** Recipients open a claim page to download the PDF or PNG and add it to LinkedIn. Anyone can scan the QR code to see whether it's valid, revoked or expired.

---

## 5. Features (all built and working)

### Design
- 6 built-in templates: Participation (Minimal, Dark), Achievement (Gold), Course Completion (Blue), Appreciation (Green), Internship (Corporate)
- Custom template upload
- Visual placement of the name, with live PDF preview
- Extra text fields: certificate title, issue date, issuer name, custom fields
- Fonts: Helvetica, Times, Courier (regular and bold)

### Importing people
- CSV upload with flexible headers (`Name`, `Full Name`, `Recipient`, `Email Address` and similar all work)
- Dry-run preview before anything is created
- Automatic duplicate removal within the file and against people already imported
- Validation of names and email addresses
- Live sync from a Google Sheet URL, with a preview first
- Google Forms: a ready-to-paste Apps Script. Each form response triggers a certificate within seconds.

### Delivery
- Background sending, so the browser can be closed
- Live progress: sent, failed, skipped
- One-click retry of failed sends
- Backup email per person: if the main address bounces, the certificate goes to the backup contact
- Custom subject and message
- Two email providers with automatic switch-over if one hits its limit

### Verification and recipient experience
- A unique QR code on every certificate
- A public verification page showing name, event, issuer, date and status
- Four states: **Valid**, **Revoked**, **Expired**, **Not found**
- Claim page: download PDF or PNG, "Add to LinkedIn profile"
- Revoke or restore any certificate, or set an expiry date

### Analytics
- Totals: sent, pending, failed, opened, claimed, revoked
- Open rate and claim rate
- Breakdown per event

### API and automation
- REST API with API keys created in the dashboard
- Issue one certificate, or a batch of up to 500 per request
- Idempotency keys stop duplicate certificates when a request is retried
- Rate limit: 120 requests per minute per key
- Works with anything that can send an HTTP POST: Zapier, Make, n8n, Power Automate, Typeform, Airtable, custom code

### Security
- Passwords hashed with bcrypt; API keys stored only as SHA-256 hashes, shown once
- Each organization's data is isolated from other organizations
- Security headers (CSP, HSTS, X-Frame-Options) on every response
- Certificate files stored privately; downloads use links that expire after 1 hour
- Daily automated backups

---

## 6. Numbers you can use

| Fact | Value | Source |
|---|---|---|
| Time to render one certificate PDF | about 250 ms on average | `docs/benchmarks.md` |
| CSV import, 500 rows | under 60 ms | `docs/benchmarks.md` |
| Size added by the QR code | about 3 KB per PDF | `docs/benchmarks.md` |
| Google Forms response to inbox | 5–15 seconds | `docs/SYSTEM_CAPABILITIES.md` |
| Batch API size | up to 500 recipients per request | code |
| Built-in templates | 6 | code |

Don't invent user counts, customer logos or testimonials. There are no real ones yet.

---

## 7. Brand (taken from the current app)

| Element | Value |
|---|---|
| Name | CertifyPro |
| Logo | White shield with a check mark, on a rounded square with an indigo-to-purple gradient |
| Primary gradient | `#6366f1` (indigo) → `#a855f7` (purple) |
| Accent | `#6366f1` |
| Dark background | `#030712` |
| Surface | `#0f172a` |
| Text | `#f8fafc` |
| Muted text | `#94a3b8` |
| Success / valid | `#10b981` |
| Error / revoked | `#f43f5e` |
| Warning / expired | `#f59e0b` |
| Font | Inter |
| Logo files | `app/static/favicon.svg`, `frontend/src/assets/mark.svg` |

The four status colors map naturally onto the verification states (valid, revoked, expired), which makes a good visual for the verification section.

---

## 8. Suggested page structure

1. **Navigation:** logo, Features, How it works, Verify, API, Log in, primary button
2. **Hero:** headline, one sentence, primary button, secondary "See how it works", plus a product visual: a certificate with its QR code next to a "Valid" verification card
3. **Logos/trust strip:** skip until there are real users. Use "Built for colleges, bootcamps and event teams" instead.
4. **Problem:** the four bad options from section 2
5. **How it works:** the 6 steps from section 4
6. **Feature grid:** Design, Import, Deliver, Verify, Analytics, API
7. **Verification spotlight:** the four states, and a "Verify a certificate" input box
8. **Integrations:** Google Forms, Google Sheets, Zapier, Make, n8n, REST API (label the last four "via API")
9. **Analytics preview:** sent, opened, claimed figures and per-event rates
10. **Security:** short list from section 5
11. **Use cases:** College fests, Hackathons, Bootcamps, Corporate training
12. **FAQ:** see section 10
13. **Final call to action**
14. **Footer:** product links, API docs (`/docs`), GitHub, contact

---

## 9. Do not claim these yet

| Don't say | Why |
|---|---|
| "Sign up free" or "Create your account" | **Only one admin account can ever be created.** After the first account, registration is locked, and production requires a secret setup token. Self-serve signup needs to be built first. |
| Pricing or plans | No billing exists |
| Team members, roles, permissions | One user per organization |
| Native Zapier, Make or LMS apps | They work through the API, not as listed marketplace apps |
| Webhooks | Not built |
| Badges, letters, tickets | The database has a field for document type, but every output is a certificate PDF |
| Custom fonts | Only Helvetica, Times and Courier |
| Drag-and-drop email builder | Subject and message text only |
| Blockchain, Open Badges, digital wallets | Not built |
| "Trusted by X organizations" or testimonials | No real users yet |
| Uptime percentages | Not measured; the free Render plan sleeps after 15 idle minutes |

Until signup exists, use **"Request access"** or **"Book a demo"** for the main button, sending to a form or email, plus **"Log in"** linking to the app.

---

## 10. FAQ drafts

- **Can recipients check that a certificate is real?** Yes. Every certificate has a QR code and a link to a public verification page.
- **What if I made a mistake on a certificate?** Revoke it, fix the data and issue it again. The verification page shows the old one as revoked.
- **What file do I need?** A CSV with a name column and an email column. Common header names are recognized automatically.
- **Can certificates go out automatically?** Yes, from a Google Form, a Google Sheet or any tool that can call an API.
- **Can I use my own design?** Yes. Upload a PNG or JPG, or start from a built-in template.
- **What if an email bounces?** You can retry failed sends, and you can give each person a backup email address.

---

## 11. Links the website needs

| Button | Target |
|---|---|
| Log in / Open app | `https://<your-domain>/` |
| API docs | `https://<your-domain>/docs` |
| Verify a certificate | `https://<your-domain>/verify/<token>` |
| Request access | a form or email you choose |

---

## 12. Prompt to paste into the website generator

> Build a modern SaaS marketing landing page for **CertifyPro**, a tool that lets organizers design a certificate, import a CSV of attendees, and email each person a personalized PDF certificate with a QR code for public verification.
>
> Audience: college event organizers, hackathon teams, bootcamps and corporate trainers.
>
> Brand: dark theme. Background `#030712`, surfaces `#0f172a`, text `#f8fafc`, muted `#94a3b8`. Primary gradient `#6366f1` → `#a855f7`. Status colors: green `#10b981` (valid), red `#f43f5e` (revoked), amber `#f59e0b` (expired). Font Inter. Logo: a white shield with a check mark on an indigo-purple rounded square.
>
> Sections: navigation; hero with a certificate and a "Valid" verification card; problem; 6-step how it works (pick template, place name, import CSV, generate, send, verify); feature grid (Design, Import, Deliver, Verify, Analytics, API); verification spotlight with the four states and a "verify a certificate" input; integrations (Google Forms, Google Sheets, REST API, and Zapier/Make/n8n via API); analytics preview; security; use cases; FAQ; final call to action; footer.
>
> Main button: "Request access". Secondary: "Log in". Don't show pricing, customer logos, testimonials, user counts, team features, or a free signup.
>
> Style references: [your reference links]
