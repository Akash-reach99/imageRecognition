"""Inspect service configuration. Network checks are opt-in and never print secrets."""

import argparse
import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv

PROVIDERS = {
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


def check(name, fields, url, online):
    values = [os.getenv(field, "").strip() for field in fields.split()]
    if not all(values):
        return "missing configuration"
    if not online or not url:
        return "configured, unverified"
    key = values[0]
    if name == "Cloudinary":
        if not re.fullmatch(r"[A-Za-z0-9_-]+", values[2]):
            return "invalid cloud name"
        url = url.format(cloud=values[2])
    if len(values) > 1:
        options = {"auth": tuple(values[:2])}
    elif name == "Gemini":
        options = {"headers": {"x-goog-api-key": key}}
    else:
        options = {"headers": {"Authorization": "Bearer " + key}}
    try:
        with requests.Session() as client:
            client.trust_env = False
            response = client.get(url, timeout=8, allow_redirects=False, **options)
        status = response.status_code
        if name == "Gemini" and "leaked" in response.text.lower():
            return "reported leaked by Google, replace key"
        if name == "Pollinations" and status == 200:
            try:
                return "accepted" if response.json().get("valid") is True else "unverified"
            except (ValueError, AttributeError):
                return "unexpected response"
        if "expired" in response.text.lower() and status in (400, 401, 403):
            return "provider mentions expiration"
        if status == 200 and "json" in response.headers.get("Content-Type", ""):
            return "accepted"
        reason = {401: "rejected", 403: "access denied", 429: "rate limited"}
        return f"{reason.get(status, 'unverified')} (HTTP {status})"
    except (requests.RequestException, UnicodeError):
        return "connection failed, unverified"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="Query provider metadata")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    for name, (fields, url) in PROVIDERS.items():
        print(name, "-", check(name, fields, url, args.online), flush=True)
