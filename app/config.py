"""Runtime settings. Files resolve relative to the checkout, even in an IDE."""

import os
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
vercel_preview = os.getenv("IMAGE_SUITE_VERCEL_PREVIEW") == "1"
cloud_url = os.getenv("IMAGE_SUITE_DATABASE_URL")
if vercel_preview and not cloud_url:
    raise RuntimeError("Vercel preview requires IMAGE_SUITE_DATABASE_URL for the hosted database.")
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
if vercel_preview:
    media_root = Path(gettempdir()) / "image-suite"
    # Keep the preview on the PostgreSQL driver shipped in pyproject.toml.
    url = url.set(drivername="postgresql+psycopg2")
    # libpq expects a file path. Recreate the public CA on this instance only.
    certificate = os.getenv("IMAGE_SUITE_DB_CA_PEM", "").strip().replace("\\n", "\n")
    if certificate:
        if "PRIVATE KEY" in certificate or not certificate.startswith("-----BEGIN CERTIFICATE-----"):
            raise RuntimeError("Supply only the database CA certificate in IMAGE_SUITE_DB_CA_PEM.")
        ssl.create_default_context(cadata=certificate)
        _ca_dir = TemporaryDirectory(prefix="image-suite-ca-")
        ca_path = Path(_ca_dir.name) / "root.crt"
        ca_path.write_text(certificate + "\n", encoding="ascii")
        url = url.update_query_dict({"sslrootcert": str(ca_path)})
    cloud_url = url.render_as_string(hide_password=False)
elif cloud_url:
    media_root = Path(os.getenv("IMAGE_SUITE_MEDIA_DIR", ROOT / "instance/cloud-media"))


class Config:
    VERCEL_PREVIEW = vercel_preview
    SECRET_KEY = os.environ["SECRET_KEY"]
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SAMESITE = "Lax"
    SQLALCHEMY_DATABASE_URI = cloud_url or os.environ["DATABASE_URL"]
    CLOUD_DATABASE = bool(cloud_url)
    REQUIRE_CLOUD_MEDIA = CLOUD_DATABASE
    # Provision this separately on persistent storage. Never create it on the runtime disk.
    OCR_STORAGE_DIR = (
        os.getenv("IMAGE_SUITE_OCR_DIR") if CLOUD_DATABASE and not vercel_preview else None
    )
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
    if vercel_preview:
        MAX_CONTENT_LENGTH = min(MAX_CONTENT_LENGTH, 4 * 1024 * 1024)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER") or MAIL_USERNAME
