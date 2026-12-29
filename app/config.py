"""Runtime settings. Files resolve relative to the checkout, even in an IDE."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
cloud_url = os.getenv("IMAGE_SUITE_DATABASE_URL")
if cloud_url is None:
    load_dotenv(ROOT / ".env")
else:
    # A hosted process must never inherit local credentials or silently fall back to SQLite.
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    url = make_url(cloud_url)
    if (
        url.get_backend_name() != "postgresql"
        or (url.username or "").split(".")[0] != "image_suite_app"
        or not url.host
        or url.query.get("sslmode") != "verify-full"
    ):
        raise RuntimeError("Cloud mode requires the app role and a verified PostgreSQL TLS URL.")
    if len(os.getenv("SECRET_KEY", "")) < 32:
        raise RuntimeError("Set a separate cloud SECRET_KEY of at least 32 characters.")

media_root = ROOT / "instance/media"
if cloud_url:
    media_root = Path(os.getenv("IMAGE_SUITE_MEDIA_DIR", ROOT / "instance/cloud-media"))


class Config:
    SECRET_KEY = os.environ["SECRET_KEY"]
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SAMESITE = "Lax"
    SQLALCHEMY_DATABASE_URI = cloud_url or os.environ["DATABASE_URL"]
    CLOUD_DATABASE = bool(cloud_url)
    REQUIRE_CLOUD_MEDIA = CLOUD_DATABASE
    # Provision this separately on persistent storage. Never create it on the runtime disk.
    OCR_STORAGE_DIR = os.getenv("IMAGE_SUITE_OCR_DIR") if CLOUD_DATABASE else None
    if CLOUD_DATABASE:
        SQLALCHEMY_ENGINE_OPTIONS = {
            "poolclass": NullPool,
            "connect_args": {"connect_timeout": 10},
            "hide_parameters": True,
        }
        SESSION_COOKIE_NAME = "image_suite_cloud"
        REMEMBER_COOKIE_NAME = "image_suite_cloud_remember"
        SESSION_COOKIE_SECURE = REMEMBER_COOKIE_SECURE = True
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    DB_PATH = str(ROOT / "analysis_history.db")
    UPLOAD_FOLDER = str(media_root / "uploads")
    PROCESSED_FOLDER = str(media_root / "processed")
    GENERATED_FOLDER = str(media_root / "generated")
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "32")) * 1024 * 1024
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER") or MAIL_USERNAME
