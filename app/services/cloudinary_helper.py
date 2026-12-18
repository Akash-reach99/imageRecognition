# cloudinary_helper.py
"""
Cloudinary Integration Helper
Handles all cloud storage operations: upload, delete, and URL resolution.

If CLOUDINARY credentials are NOT set in .env, every function gracefully
returns None / False so the app falls back to local storage automatically.
"""

import os
import re
import tempfile
import time
from urllib.parse import urlsplit

import requests
from dotenv import load_dotenv

load_dotenv()

CLOUD_NAME = os.getenv("CLOUDINARY_CLOUD_NAME", "")
API_KEY = os.getenv("CLOUDINARY_API_KEY", "")
API_SECRET = os.getenv("CLOUDINARY_API_SECRET", "")

_configured = False

# Only configure if all three keys are present
if CLOUD_NAME and API_KEY and API_SECRET:
    try:
        import cloudinary
        import cloudinary.uploader
        import cloudinary.utils

        cloudinary.config(
            cloud_name=CLOUD_NAME, api_key=API_KEY, api_secret=API_SECRET, secure=True
        )
        _configured = True

    except Exception as e:
        print(f"[CLOUDINARY] ERROR - Configuration failed: {e}")
else:
    print("[CLOUDINARY] WARNING - Keys not set. Using local storage only.")


# ─────────────────────────────────────────────
# Public helpers
# ─────────────────────────────────────────────


def is_enabled() -> bool:
    """Return True only when Cloudinary is fully configured."""
    return _configured


def _asset(value):
    if not CLOUD_NAME or not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or parsed.netloc != "res.cloudinary.com"
        or parsed.query
        or parsed.fragment
    ):
        return None
    match = re.fullmatch(
        rf"/{re.escape(CLOUD_NAME)}/image/(upload|authenticated)/"
        r"(?:s--[A-Za-z0-9_-]+--/)?(?:v[0-9]+/)?([A-Za-z0-9_/-]+)[.]([A-Za-z0-9]+)",
        parsed.path,
    )
    return match.groups() if match else None


def is_cloudinary_url(value):
    return _asset(value) is not None


def upload_image(local_path: str, folder: str = "uploads") -> str | None:
    """
    Upload a local image file to Cloudinary.

    Args:
        local_path : absolute path to the image on disk
        folder     : Cloudinary folder name (uploads / processed / generated)

    Returns:
        secure_url (str) on success, or None on failure / disabled.
    """
    if not _configured:
        return None

    if not local_path or not os.path.exists(local_path):
        print(f"[CLOUDINARY] File not found: {local_path}")
        return None

    try:
        result = cloudinary.uploader.upload(
            local_path,
            folder=f"ai-image-suite/{folder}",
            resource_type="image",
            type="authenticated",
            overwrite=False,
        )
        url = result.get("secure_url")

        if not is_cloudinary_url(url) or _asset(url)[0] != "authenticated":
            return None
        return url
    except Exception:
        print("[CLOUDINARY] Upload failed. Using local storage.")
        return None


def delete_image(url):
    asset = _asset(url)
    if not _configured or not asset:
        return False
    delivery, public_id, _ = asset
    try:
        result = cloudinary.uploader.destroy(public_id, resource_type="image", type=delivery)
        return result.get("result") in {"ok", "not found"}
    except Exception:
        print("[CLOUDINARY] Delete failed.")
        return False


IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def fetch_image(url):
    """Keep download credentials server-side. Legacy assets use public delivery."""
    asset = _asset(url)
    if not asset:
        return None
    delivery, public_id, extension = asset
    try:
        if delivery == "authenticated":
            if not _configured:
                return None
            url = cloudinary.utils.private_download_url(
                public_id, extension, type=delivery, expires_at=int(time.time()) + 60
            )
        response = requests.get(url, timeout=30, allow_redirects=False)
        mime = response.headers.get("Content-Type", "").split(";")[0]
        if response.status_code == 200 and mime in IMAGE_TYPES:
            return response.content, mime
    except Exception:
        # Request exceptions can contain signed URLs.
        print("[CLOUDINARY] Download failed.")
    return None


def download_to_temp(url):
    image = fetch_image(url)
    if not image:
        return None
    data, mime = image
    with tempfile.NamedTemporaryFile(delete=False, suffix=IMAGE_TYPES[mime]) as tmp:
        tmp.write(data)
    return tmp.name
