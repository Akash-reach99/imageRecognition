"""Check hosted settings without connecting to any database or loading real secrets."""

import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy.pool import NullPool

CONFIG = Path(__file__).resolve().parents[1] / "app" / "config.py"
URL = "postgresql://image_suite_app@example.invalid/postgres?sslmode=verify-full"


class CloudConfigTests(unittest.TestCase):
    def settings(self, url, secret="a" * 32, **extra):
        with (
            patch.dict(
                os.environ, IMAGE_SUITE_DATABASE_URL=url, SECRET_KEY=secret, clear=True, **extra
            ),
            patch("dotenv.load_dotenv", side_effect=AssertionError("Local .env was accessed")),
        ):
            config = runpy.run_path(str(CONFIG))["Config"]
            self.assertEqual(os.environ["PYTHON_DOTENV_DISABLED"], "1")
            return config

    def test_vercel_uses_temporary_media_and_cloud_only(self):
        config = self.settings(
            URL,
            IMAGE_SUITE_VERCEL_PREVIEW="1",
            IMAGE_SUITE_MEDIA_DIR="laptop-media",
            IMAGE_SUITE_OCR_DIR="laptop-scans",
            MAX_UPLOAD_MB="32",
        )
        self.assertTrue(config.VERCEL_PREVIEW and config.REQUIRE_CLOUD_MEDIA)
        self.assertEqual(
            config.SQLALCHEMY_DATABASE_URI, URL.replace("postgresql:", "postgresql+psycopg2:")
        )
        self.assertEqual(config.MAX_CONTENT_LENGTH, 4 * 1024 * 1024)
        self.assertIsNone(config.OCR_STORAGE_DIR)
        for path in (config.UPLOAD_FOLDER, config.PROCESSED_FOLDER, config.GENERATED_FOLDER):
            self.assertEqual(Path(path).parent, Path(tempfile.gettempdir()) / "image-suite")

    def test_vercel_cannot_fall_back_to_laptop(self):
        with (
            patch.dict(os.environ, IMAGE_SUITE_VERCEL_PREVIEW="1", clear=True),
            patch("dotenv.load_dotenv", side_effect=AssertionError("Local .env was accessed")),
            self.assertRaisesRegex(RuntimeError, "IMAGE_SUITE_DATABASE_URL"),
        ):
            runpy.run_path(str(CONFIG))

    def test_vercel_rejects_a_private_key_in_the_certificate_setting(self):
        with self.assertRaisesRegex(RuntimeError, "only the database CA certificate"):
            self.settings(
                URL,
                IMAGE_SUITE_VERCEL_PREVIEW="1",
                IMAGE_SUITE_DB_CA_PEM="PRIVATE KEY",
            )

    def test_cloud_uses_separate_sessions_media_and_database(self):
        for url in (URL, URL.replace("image_suite_app@", "image_suite_app.project@")):
            with self.subTest(url=url):
                config = self.settings(url)
                self.assertTrue(config.CLOUD_DATABASE)
                self.assertEqual(config.SQLALCHEMY_DATABASE_URI, url)
                self.assertIs(config.SQLALCHEMY_ENGINE_OPTIONS["poolclass"], NullPool)
                self.assertTrue(config.SESSION_COOKIE_SECURE and config.REMEMBER_COOKIE_SECURE)
                self.assertEqual(Path(config.UPLOAD_FOLDER).parent.name, "cloud-media")

    def test_rejects_privileged_role_unverified_tls_and_short_secret(self):
        for url in (
            URL.replace("image_suite_app", "postgres"),
            URL.replace("verify-full", "require"),
        ):
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                self.settings(url)
        with self.assertRaises(RuntimeError):
            self.settings(URL, secret="short")
