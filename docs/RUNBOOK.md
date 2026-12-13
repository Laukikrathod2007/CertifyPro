# CertifyPro runbook

How the live service is put together, how to look after it, and what to do when something goes wrong.
Written so that you can run it from any computer with only a browser and your accounts.

---

## 1. What is where

| What | Where | Notes |
|---|---|---|
| The website and the app | https://certifypro.cv | `www.certifypro.cv` and `http://` redirect here |
| Sign-in page | https://certifypro.cv/login | Dashboard at `/dashboard` |
| Hosting (the server) | Render, service **certifypro**, Singapore | Free plan. Real address: certifypro-ylrn.onrender.com |
| Source code | GitHub, `Laukikrathod2007/CertifyPro`, branch `main` | A push deploys automatically once checks pass |
| Database | Neon, project **certifypro**, branch **production** | Region ap-southeast-1 |
| Certificate PDFs and templates | Neon object storage, private bucket **uploads** | Daily database backups live under `backups/` |
| Email sending | Brevo, sender `certificates@certifypro.cv` | Domain `certifypro.cv` is verified in Brevo |
| Domain | `certifypro.cv` (nameservers at hola.cv) | See section 7 for renewal |
| Owner account | `rathodlaukik184@gmail.com` | The first account on the deployment |
| Uptime monitor | UptimeRobot | Keep it pointed at `https://certifypro.cv/ready` every 5 minutes |

## 2. Settings that matter (Render, Environment tab)

Only the names are listed here. Values are in Render and in your password manager. `render.yaml` lists the same names.

| Name | What it does |
|---|---|
| `SECRET_KEY` | Signs sign-in sessions. Changing it signs everyone out. |
| `DATABASE_URL` | The Neon connection string |
| `VERIFY_BASE_URL` | Must be `https://certifypro.cv`. Every QR code, claim link and reset link is built from it. |
| `SENDER_EMAIL` | `certificates@certifypro.cv` |
| `BREVO_API_KEY` | Email sending. Paste it with no space or new line at the end. |
| `RESEND_API_KEY` | Leave empty (not used) |
| `STORAGE_BACKEND` | `r2` (this value selects the S3-compatible storage) |
| `R2_ENDPOINT`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_REGION`, `R2_FORCE_PATH_STYLE` | Where PDFs and templates are stored |
| `ORG_DAILY_EMAIL_LIMIT` | Emails one organization may send per day (default 100, `0` means no limit) |
| `SIGNUP_INVITE_CODES` | Optional shared codes for people you onboard by hand |
| `ADMIN_EMAILS`, `ACCESS_NOTIFY_EMAIL` | Optional. Who may review access requests, and where new-request emails go. |

Keep a private copy of every value (in a password manager) so the service can be rebuilt if Render is ever lost.

## 3. Everyday jobs

**Give someone an account.** They ask on the website. You get an email. Sign in, open **Access requests**,
press **Approve and send invite**. They get a personal link that works once and lasts 7 days.

**Someone forgot their password.** They use "Forgot your password?" on the sign-in page. If email is down, run
`python scripts/reset_password.py their@email` in the project folder with a `.env` that has the production `DATABASE_URL`.

**Move an account to another email.** `python scripts/change_email.py old@x.com new@x.com`. The password and data stay.

**Send a certificate again.** Recipients, click the person, **Send again**, then open **Send** and press the send button.
To resend to everyone: Send page, **Queue everyone again**.

**Erase one person's data** (a privacy request). Recipients, click the person, **Erase data**. This cannot be undone.

**Choose the email design.** Send page, **Email design**. It applies to the whole organization.

**Change who may send more.** Raise `ORG_DAILY_EMAIL_LIMIT` in Render. Brevo's free plan allows 300 emails a day in
total across all customers, so raising it only helps while the total stays under that.

## 4. Backups and restoring

- A GitHub Action named **Daily database backup** runs every night (about 01:47 India time) and stores a
  compressed copy of the database in the `uploads` bucket under `backups/`. The newest 14 are kept.
- GitHub emails you if a run fails. You can also open the repository's **Actions** tab and press **Run workflow** to take one now.
- The PDFs themselves are in the same bucket and are not part of that dump. If they are ever lost, open **Design** and save the
  layout: saving re-makes every PDF from the database. It does not email anyone.

**Restore** (only if data is lost or damaged):
1. In Neon, create a new empty branch (or a new empty database).
2. Download the newest `backups/certifypro_db_<date>.sql.gz` from the bucket.
3. Run `gunzip -c certifypro_db_<date>.sql.gz | psql "<connection string of the empty branch>"`.
4. Check the data (users, recipients) looks right, then point `DATABASE_URL` in Render at the restored database and redeploy.

You have not done a trial restore yet. Do one when you have time, into a throwaway Neon branch, so the first real
restore is not also the first attempt.

## 5. When something is wrong

| What you see | Likely cause | What to do |
|---|---|---|
| Site takes about a minute to open | Render's free plan had put the server to sleep | Wait once. The uptime monitor should prevent this; check it is still running every 5 minutes. |
| Site shows an error or will not open | Render deploy failed, or Render is down | Render, **Deploys** tab: read the log. To go back, open the last good deploy and press **Rollback**. Check https://status.render.com. |
| UptimeRobot says `/ready` is failing | Database not reachable | Open Neon and check the project is not paused or out of quota. |
| Emails are not arriving | Brevo key wrong or revoked, daily limit hit, or the domain record broke | Brevo dashboard: check **Statistics** and **Domains**. In CertifyPro the Send page shows each failure and the daily-limit panel. |
| "Email sending ready" badge is missing | `BREVO_API_KEY` or `SENDER_EMAIL` missing in Render | Fix in Render, the service restarts by itself. |
| QR codes open a 404 | `VERIFY_BASE_URL` is wrong | Set it to `https://certifypro.cv`, then resend affected certificates (Send again). |
| Nobody can sign in after a change | `SECRET_KEY` was changed | Expected: everyone signs in again. |
| A customer cannot create an account from the invite | Link expired (7 days) or already used | Access requests, open the person, **Send a new invite**. |
| The backup workflow failed | A GitHub secret is missing or the database string changed | Open the failed run, the first step names what is missing. Re-add the secret (see SETUP_GUIDE step 3). |
| A new version of the app broke something | A recent change | Render, **Deploys**, **Rollback** to the previous deploy. Database changes only move forward, so tell me before rolling back across a migration. |

## 6. Limits of the free plans, and when to upgrade

| Service | Free limit | Upgrade when |
|---|---|---|
| Render | Sleeps after 15 minutes without visits; one small server | Customers complain about the first load, or you send large batches. The paid plan is a few dollars a month. |
| Neon database | Small storage and compute allowance; wakes in about a second after idle | Storage in the Neon dashboard nears the limit. |
| Neon object storage | 5 GB (roughly 100,000 certificates) | Usage nears 4 GB. |
| Brevo | 300 emails a day in total | You have more than 2 or 3 active customers sending on the same day. |
| GitHub Actions | Free minutes for a public repository | Never, for this use. |

## 7. Things that expire (put these in your calendar)

- **Domain `certifypro.cv`:** renew every year, and turn on auto-renew at your registrar. If the domain lapses, the website,
  every QR code on every certificate and all email sending stop working. This is the most important date to protect.
- **API keys** (Brevo, storage, Neon): rotate them if one is ever pasted somewhere public. Put the new value in Render with no
  trailing space or new line.
- **Invite links:** 7 days.
- **Reset links:** 30 minutes.

## 8. Security habits
- Use a password manager and a unique password for GitHub, Render, Neon, Brevo and the domain registrar. Turn on two-step
  sign-in on each.
- Never paste keys or passwords into chat or into the code.
- The owner account can see every customer's access request, so sign out on shared computers.

## 9. Using it from anywhere
Everything is on the web. From any phone or computer, open https://certifypro.cv/login and sign in. Nothing needs to be
installed. To change the code, clone the repository, run it as described in the README, push to `main`, and Render deploys it
after the checks pass.
