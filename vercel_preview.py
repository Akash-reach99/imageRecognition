"""Vercel's WSGI entrypoint. Keep the desktop launcher and local .env separate."""

import os

os.environ["IMAGE_SUITE_VERCEL_PREVIEW"] = "1"

from app import app as app  # noqa: E402
