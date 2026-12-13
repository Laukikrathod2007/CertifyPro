# Accounts, sign-up and password reset

## Who can create an account

| Mode | How it is set | Who can sign up |
|---|---|---|
| First admin | No user exists yet | The first person, using `BOOTSTRAP_ADMIN_TOKEN` in production |
| Invite | `SIGNUP_INVITE_CODES=code1,code2` | Anyone with one of the codes |
| Open | `SIGNUP_OPEN=true` | Anyone |
| Closed | none of the above | Nobody (the default) |

`GET /auth/setup-required` reports the current mode in its `signup` field.

## How new customers get an account (request, review, invite)

1. **Request.** A visitor fills in the form under "Your first batch, this week." on https://certifypro.cv
   (name, work email, organization, what they issue, rough volume, optional note). It is saved, they get a
   confirmation email, and the owner gets a "New access request" email.
2. **Review.** The owner opens **Access requests** in the dashboard sidebar (it shows a "N new" badge).
   Each request opens in a side panel with everything the person wrote.
3. **Approve or decline.**
   - **Approve and send invite** emails a personal link (`/signup?invite=...`). It is tied to that email
     address, works once, and expires after 7 days. Sending a new invite cancels the earlier link.
   - **Decline** sends a short, polite email (you confirm first). A declined person can be approved later.
4. **Sign up.** The link opens a page that greets them by organization, fixes their email, and asks only
   for a name and password. Then they name their organization and land in the dashboard. The request then
   shows as **Joined**.

Who the owner is: the first account created on the deployment, or the addresses in `ADMIN_EMAILS`
(comma separated) if you set it. New-request emails go to `ACCESS_NOTIFY_EMAIL` if set, otherwise to the
owner's sign-in address. Only the owner sees the page and the API under `/api/admin/`.

Safeguards: the public form allows 5 requests an hour per address and 2 a day per email, has a hidden
field that traps bots, and gives the same answer whether or not an email is already known. Invite tokens
are stored only as a hash, so a database leak does not leak working invites. The older shared
`SIGNUP_INVITE_CODES` still work for people you onboard by hand.

## Forgotten password

**By email (users).** On the sign-in screen, "Forgot your password?" asks for the account email and calls
`POST /auth/forgot-password`. The answer is always the same ("If that email has an account, a reset link is on
its way"), so it cannot be used to find out which addresses have accounts. If the account exists and is active,
a link to `{VERIFY_BASE_URL}/reset-password?token=...` is emailed through Brevo or Resend.

- The link works once and expires after 30 minutes. It is tied to the current password, so choosing a new password
  (or any earlier reset) invalidates every older link.
- The token carries no `sub` claim, so it can never be used as a sign-in token.
- `POST /auth/reset-password` takes `{token, new_password}`. Passwords must be 8 characters to 72 bytes.
- Limits: 3 requests per hour per email and 10 per hour per address (every request counts, known or not).
  Failed reset attempts share the sign-in limit per address.
- Needs a working email provider. If none is configured the request still returns the same answer, and the
  failure is written to the server log.

**By an operator.** When email is not set up yet:

```
python scripts/reset_password.py someone@example.com
```

## Related limits

| Limit | Value |
|---|---|
| Failed sign-ins | 10 per account and 30 per address in 15 minutes |
| Sign-up attempts | 5 per hour per address |
| Access requests (website form) | 5 per hour per address, 2 per day per email |
| Emails per organization per day | `ORG_DAILY_EMAIL_LIMIT` (default 100, 0 = off) |
