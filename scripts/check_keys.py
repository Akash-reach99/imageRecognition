"""Inspect service configuration. Network checks are opt-in and never print secrets."""

import argparse
import os
import re
import smtplib
import ssl
from pathlib import Path

import requests
from dotenv import load_dotenv

PROVIDERS = {
    "Cloudflare": (
        "CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID",
        "https://api.cloudflare.com/client/v4/user/tokens/verify",
    ),
    "Groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1/models"),
    "Gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/models"),
    "Hugging Face": ("HF_API_KEY", "https://huggingface.co/api/whoami-v2"),
    "Pollinations": ("POLLINATIONS_API_KEY", "https://gen.pollinations.ai/account/key"),
    "Imagga": ("IMAGGA_API_KEY IMAGGA_API_SECRET", "https://api.imagga.com/v2/usage"),
    "Cloudinary": (
        "CLOUDINARY_API_KEY CLOUDINARY_API_SECRET CLOUDINARY_CLOUD_NAME",
        "https://api.cloudinary.com/v1_1/{cloud}/ping",
    ),
    "Email": ("MAIL_USERNAME MAIL_PASSWORD", None),
}


def check_email(username, password):
    """Authenticate over verified TLS without sending mail."""
    host = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    try:
        port = int(os.getenv("MAIL_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=8) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(username, password)
        return "SMTP login accepted"
    except smtplib.SMTPAuthenticationError as error:
        return "SMTP login rejected" if error.smtp_code == 535 else "SMTP login unverified"
    except (OSError, ValueError, OverflowError):
        return "SMTP connection or TLS failed, unverified"


def classify(name, response):
    status = response.status_code
    if status != 200:
        message = response.text.lower()
        if status in (400, 401, 403):
            if name == "Gemini" and "leaked" in message:
                return "reported leaked by Google, replace key"
            if "expired" in message:
                return "provider mentions expiration"
            if "invalid_api_key" in message or "api key not valid" in message:
                return "invalid key"
        if status in (400, 402, 403, 429) and any(
            s in message for s in ("quota", "insufficient credits", "insufficient balance")
        ):
            return f"provider reports quota or credit issue (HTTP {status})"
        reasons = {
            401: "rejected",
            402: "payment required",
            403: "access denied",
            429: "rate limited",
        }
        return f"{reasons.get(status, 'unverified')} (HTTP {status})"
    try:
        data = response.json()
    except ValueError:
        return "unexpected response"
    if not isinstance(data, dict) or data.get("error"):
        return "unverified"
    if name == "Cloudflare":
        result = data.get("result")
        state = result.get("status") if isinstance(result, dict) else None
        if state in ("disabled", "expired", "revoked"):
            return f"token {state}"
        return "token active" if data.get("success") is True and state == "active" else "unverified"
    if name == "Pollinations":
        if data.get("valid") is False:
            return "rejected"
        valid = data.get("valid") is True
    elif name == "Cloudinary":
        valid = data.get("status") == "ok"
    elif name == "Imagga":
        valid = isinstance(data.get("status"), dict) and data["status"].get("type") == "success"
    elif name == "Hugging Face":
        valid = bool(data.get("id"))
    else:
        valid = isinstance(data.get("models" if name == "Gemini" else "data"), list)
    return "accepted" if valid else "unverified"


def check(name, fields, url, online):
    values = [os.getenv(field, "").strip() for field in fields.split()]
    if not all(values):
        return "missing configuration"
    if not online:
        return "configured, unverified"
    if name == "Email":
        return check_email(*values)
    key = values[0]
    if name == "Cloudflare" and not re.fullmatch(r"[0-9a-fA-F]{32}", values[1]):
        return "invalid account ID format"
    if name == "Cloudinary":
        if not re.fullmatch(r"[A-Za-z0-9_-]+", values[2]):
            return "invalid cloud name"
        url = url.format(cloud=values[2])
    if name in ("Cloudinary", "Imagga"):
        options = {"auth": tuple(values[:2])}
    elif name == "Gemini":
        options = {"headers": {"x-goog-api-key": key}}
    else:
        options = {"headers": {"Authorization": "Bearer " + key}}
    try:
        with requests.Session() as client:
            client.trust_env = False
            response = client.get(url, timeout=8, allow_redirects=False, **options)
            # Account-owned Cloudflare tokens have a separate verification endpoint.
            if name == "Cloudflare" and response.status_code in (400, 401, 403):
                if "expired" not in response.text.lower():
                    account_url = url.replace("/user/", f"/accounts/{values[1]}/")
                    response = client.get(account_url, timeout=8, allow_redirects=False, **options)
        return classify(name, response)
    except (requests.RequestException, UnicodeError, ValueError):
        return "connection failed, unverified"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--online",
        action="store_true",
        help="Query metadata and test SMTP login without sending mail",
    )
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    for name, (fields, url) in PROVIDERS.items():
        print(name, "-", check(name, fields, url, args.online), flush=True)
