# Accounts, sign-up and password reset

## Who can create an account

| Mode | How it is set | Who can sign up |
|---|---|---|
| First admin | No user exists yet | The first person, using `BOOTSTRAP_ADMIN_TOKEN` in production |
| Invite | `SIGNUP_INVITE_CODES=code1,code2` | Anyone with one of the codes |
| Open | `SIGNUP_OPEN=true` | Anyone |
| Closed | none of the above | Nobody (the default) |

`GET /auth/setup-required` reports the current mode in its `signup` field.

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
| Emails per organization per day | `ORG_DAILY_EMAIL_LIMIT` (default 100, 0 = off) |
