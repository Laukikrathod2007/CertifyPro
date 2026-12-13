# What is left to set up (step by step)

Everything in the app works today. These steps are the parts only you can do, because they need your
accounts or your inbox. Do them in this order. Each one is independent, so you can stop after any step.

---

## Step 1. Check that email really arrives (5 minutes)

1. Open https://certifypro.cv/login and sign in.
2. Open **Send**. In "Email design", click a design (Midnight, Ivory, Amber or Minimal). Your choice is saved.
3. Open **Recipients**, click your own test row, then click **Send again**. Go back to **Send** and press **Send to 1**.
4. Open the email in Gmail. Check that the design, logo and "View and share your certificate" button look right,
   and that the QR code on the PDF opens a page on `certifypro.cv`.
5. Sign out. On the sign-in page click **Forgot your password?**, enter your email, and check that the
   reset email arrives and the link works.

If something looks wrong, send me a screenshot.

## Step 2. Resend the two old test certificates (2 minutes)

The old PDFs have a wrong QR address baked in, so they need to be sent again.

1. **Recipients**, click the person, click **Send again** in the side panel.
2. Do this for both test people, then open **Send** and press **Send to 2**.

This builds a fresh PDF with the correct address. (You do not need any special reset. "Already sent" only
blocks a normal send, and **Send again** moves the person back to waiting.)

## Step 3. Turn on the daily database backup (10 minutes)

The backup runs on GitHub for free and stores a compressed copy of your database in your private bucket,
keeping the newest 14.

1. In **Neon** (console.neon.tech), open your project, click **Connect**, switch **Connection pooling** OFF,
   and copy the connection string. It must contain `sslmode=require` and no `-pooler` in the host name.
2. In **GitHub**, open your CertifyPro repository, then **Settings, Secrets and variables, Actions,
   New repository secret**. Add these six secrets (names exactly as written):

   | Name | Value |
   |---|---|
   | `BACKUP_DATABASE_URL` | the string from step 1 |
   | `R2_ENDPOINT` | the same value as in Render |
   | `R2_ACCESS_KEY_ID` | the same value as in Render |
   | `R2_SECRET_ACCESS_KEY` | the same value as in Render |
   | `R2_BUCKET_NAME` | the same value as in Render |
   | `R2_REGION` | the same value as in Render |

3. Open the **Actions** tab, choose **Daily database backup**, click **Run workflow**. It should finish
   green in about 2 minutes. If it fails, the log says which secret is missing.
4. Check the bucket: there should be a file named `backups/certifypro_db_<date>.sql.gz`.

**To restore** (only if you ever lose data): create an empty Neon branch, download the newest backup file,
then run `gunzip -c certifypro_db_<date>.sql.gz | psql "<connection string of the empty branch>"`.
Uploaded certificate PDFs live in the same bucket and are not part of this dump.

## Step 4. Remove the Neon key that is no longer needed (2 minutes)

The Neon setup tool created an account-wide key (id `3635844`) that can reach everything in your Neon
account. The app does not use it.

1. Neon console, your account, **API keys**, delete the key with id 3635844.
   Or in a terminal: `neon api-keys revoke 3635844`.
2. If any AI tool config on your computer contains a Neon key, remove it there too.

## Step 5. Set where "Request access" sends people (2 minutes)

Today the landing page's **Request access** button opens your LinkedIn.
To make it open an email instead, tell me the address, or edit `ACCESS_EMAIL` near the top of
`CertifyPro_Landing\site\assets\js\page.js`, then run `python sync_to_backend.py` in `CertifyPro_Landing`,
commit and push.

## Step 6. Optional clean-up (only if you want)

- Delete the two local git branches that still hold the old personal data:
  `git branch -D backup/pre-scrub backup/pre-landing-scrub` (run inside `certificate_system`).
  They are not on GitHub.

---

## Deciding later

- **How people get accounts.** Today it is invite-only: put codes in the `SIGNUP_INVITE_CODES` setting in
  Render (comma separated) and give a code to each person. Setting `SIGNUP_OPEN=true` opens public signup.
- **Free-plan limits.** The free Render service sleeps when idle (the first visit can take about a minute),
  and Brevo's free plan has a daily send limit. Paid plans remove both.
