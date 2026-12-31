# SMTP email and OTP

[All connections](README.md) · **Required for registration and email sign-in**

Flask generates a code. The mail provider delivers it to the inbox. PostgreSQL holds a keyed digest and the expiry. A successful code check lets the registration or sign-in flow continue.

1. Choose a sending mailbox that supports STARTTLS. For the Gmail example, follow [Google's app password instructions](https://support.google.com/accounts/answer/185833) if the account is eligible. Enable two-step verification first. Other providers have their own SMTP credentials.
2. Edit `.env` locally or set equivalent backend secrets for hosting. Restart Flask.

```dotenv
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=YOUR_SENDING_ADDRESS
MAIL_PASSWORD=YOUR_SMTP_CREDENTIAL
```

3. Run the [key checks](README.md#configure-and-check-api-keys). Look for **Email** and `SMTP login accepted`. This establishes a secure login without sending a message.
4. Test delivery separately by requesting a code for your own test inbox. Use the newest code within ten minutes. It allows five attempts and can be used successfully once.

## Diagnose one attempt

From the linked project directory, run this PowerShell command just after the attempt.

```powershell
npx.cmd vercel logs --environment preview --limit 100 | Select-String -SimpleMatch '[AUTH]'
```

Group events by the random trace value. Each HTTP request gets a separate trace. Read timestamps in order. Registration normally goes through `registration_requested`, `code_generated`, `smtp_accepted` and `verification_pending`. Only a successful database commit produces the pending event. The later verification request should show `code_verified` and `account_created`.

- `otp_skipped_no_eligible_account` means the login route skipped sending. New users must sign up first. The login page gives the same response either way.
- `mail_failed` reports the failure category and an SMTP status when available. Check credentials, recipient rejection, TLS or connectivity accordingly.
- `smtp_accepted` confirms handoff only. Check sender delivery notices for later rejection. A Sent copy alone cannot establish inbox delivery.
- `verification_store_failed` means the message may have been sent but the new code cannot be redeemed. Check database access before retrying.
- `csrf_rejected` or `rate_limited` means the request stopped before the login or signup handler.

Keep logs private. Never add raw provider replies, request bodies, account identifiers, codes, session tokens or passwords to authentication logs.

[SMTP settings](../../app/config.py) · [Verification logic](../../app/services/verification.py)
