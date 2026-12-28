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

If login fails, check mailbox permissions, SMTP credentials and outbound connectivity. If login works but the code never arrives, check spam, delivery restrictions and the sender address. Never store a real verification code in these notes.

[SMTP settings](../../app/config.py) · [Verification logic](../../app/services/verification.py)
