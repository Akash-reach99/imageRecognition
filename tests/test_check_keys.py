import os
import smtplib
import unittest
from unittest.mock import Mock, patch

from scripts.check_keys import PROVIDERS, check, classify


def response(status=200, data=None, text=""):
    result = Mock(status_code=status, text=text)
    result.json.return_value = data
    return result


class KeyChecks(unittest.TestCase):
    def setUp(self):
        config = {key: "a" * 32 for fields, _ in PROVIDERS.values() for key in fields.split()}
        self.enterContext(patch.dict(os.environ, config, clear=True))
        self.client = self.enterContext(patch("scripts.check_keys.requests.Session"))
        self.get = self.client.return_value.__enter__.return_value.get
        self.smtp = self.enterContext(patch("scripts.check_keys.smtplib.SMTP"))

    def test_offline_and_missing_never_connect(self):
        for name, args in PROVIDERS.items():
            self.assertEqual(check(name, *args, False), "configured, unverified")
        os.environ.pop("CLOUDFLARE_ACCOUNT_ID")
        self.assertEqual(
            check("Cloudflare", *PROVIDERS["Cloudflare"], True), "missing configuration"
        )
        self.client.assert_not_called()
        self.smtp.assert_not_called()

    def test_account_token_fallback(self):
        active = response(data={"success": True, "result": {"status": "active"}})
        self.get.side_effect = [response(401), active]
        self.assertEqual(check("Cloudflare", *PROVIDERS["Cloudflare"], True), "token active")
        self.assertIn("/accounts/", self.get.call_args.args[0])
        for call in self.get.call_args_list:
            self.assertFalse(call.kwargs["allow_redirects"])
            self.assertTrue(call.kwargs["headers"]["Authorization"].startswith("Bearer "))

    def test_no_false_success(self):
        for name in PROVIDERS:
            self.assertEqual(classify(name, response(data={})), "unverified")
        self.assertEqual(classify("Pollinations", response(data={"valid": False})), "rejected")
        expired = response(data={"result": {"status": "expired"}})
        self.assertEqual(classify("Cloudflare", expired), "token expired")

    def test_provider_errors_are_redacted(self):
        for code, message, expected in [
            (401, "invalid", "rejected"),
            (403, "expired", "expiration"),
            (429, "quota exceeded", "quota"),
            (429, "retry", "rate limited"),
            (402, "", "payment required"),
        ]:
            result = classify("Groq", response(code, text=message + " private-detail"))
            self.assertIn(expected, result)
            self.assertNotIn("private-detail", result)

    def test_email_login_only(self):
        smtp = self.smtp.return_value.__enter__.return_value
        self.assertEqual(check("Email", *PROVIDERS["Email"], True), "SMTP login accepted")
        self.assertEqual([c[0] for c in smtp.method_calls], ["starttls", "login"])
        smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private-detail")
        self.assertEqual(check("Email", *PROVIDERS["Email"], True), "SMTP login rejected")
