"""Check the hosted database without starting the server or contacting AI or mail providers."""

import argparse
import os
import secrets
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values
from sqlalchemy.orm import Session


def load_settings():
    if "IMAGE_SUITE_DATABASE_URL" not in os.environ:
        settings = dotenv_values(Path(__file__).resolve().parents[1] / ".env.supabase")
        for key in ("IMAGE_SUITE_DATABASE_URL", "SECRET_KEY"):
            if not settings.get(key):
                raise SystemExit(f"Missing {key} in .env.supabase.")
            os.environ[key] = settings[key]


def test_write(conn):
    from app import db
    from app.history_db import insert_history
    from app.models import PendingVerification, User, utc_now
    from app.services import verification
    from app.services.media import save_cloud_link

    name = "probe_" + secrets.token_hex(12)
    code = "123456"
    password = secrets.token_urlsafe(24)
    # The outer transaction owns every write, including commits inside redeem_code.
    with conn.connection.begin() as transaction:
        try:
            with Session(conn.connection, join_transaction_mode="rollback_only") as session:
                user = User(username=name, email=f"{name}@example.invalid")
                user.set_password(password)
                session.add(user)
                session.flush()
                user_id = user.id
                session.refresh(user)
                if not user.check_password(password):
                    raise RuntimeError("Password verification failed")
                session.add(
                    PendingVerification(
                        id=name,
                        user_id=user_id,
                        email=user.email,
                        purpose="login",
                        expires_at=utc_now() + timedelta(minutes=2),
                        digest=verification._digest(name, code),
                    )
                )
                session.flush()
                with patch.object(db, "session", session):
                    if verification.redeem_code("login", name, code) is None:
                        raise RuntimeError("Code verification failed")

            filename = name + ".png"
            image_id = insert_history(
                conn, user_id, filename, {"source": "generation", "prompt": "100%?"}
            )
            save_cloud_link(conn, image_id, "https://example.invalid/sample.png")
            conn.execute(
                "INSERT INTO history_media (image_id, folder, filename, url) VALUES (?, ?, ?, ?)",
                (image_id, "uploads", name + "_ref.png", "https://example.invalid/ref.png"),
            )
            conn.executemany(
                "INSERT INTO image_tags (image_id, tag_name, source) VALUES (?, ?, ?)",
                [(image_id, "test", "probe"), (image_id, "sample", "probe")],
            )
            conn.execute(
                "INSERT INTO standalone_media (folder, filename, user_id, cloud_url) VALUES (?, ?, ?, ?)",
                ("processed", filename, user_id, "https://example.invalid/edit.png"),
            )
            row = conn.execute(
                "SELECT count(*) AS total FROM upload_history h "
                "JOIN image_tags t ON t.image_id=h.id JOIN cloud_assets c ON c.image_id=h.id "
                "JOIN history_media r ON r.image_id=h.id "
                "JOIN standalone_media m ON m.filename=h.filename AND m.user_id=h.user_id "
                "WHERE h.user_id=? AND h.id=? AND h.predictions LIKE ? AND m.cloud_url IS NOT NULL",
                (user_id, image_id, "%100%?%"),
            ).fetchone()
            if row["total"] != 2:
                raise RuntimeError("History check failed")
        finally:
            transaction.rollback()
    if conn.execute('SELECT id FROM "user" WHERE username=?', (name,)).fetchone():
        raise RuntimeError("Rollback failed")
    print("Password, OTP, history, tags and media references passed. Test rows rolled back.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-write", action="store_true", help="Roll back synthetic test rows.")
    args = parser.parse_args()
    load_settings()
    from app import app, initialize
    from app.history_db import get_db_connection

    if not app.config["CLOUD_DATABASE"]:
        raise SystemExit("Cloud database is required.")
    initialize()
    with app.app_context(), closing(get_db_connection()) as conn:
        role = conn.execute(
            "SELECT current_schema AS namespace, current_user AS login, rolsuper, rolbypassrls "
            "FROM pg_roles WHERE rolname=current_user"
        ).fetchone()
        if (
            role["namespace"] != "image_suite"
            or role["login"] != "image_suite_app"
            or role["rolsuper"]
            or role["rolbypassrls"]
        ):
            raise SystemExit("Unexpected schema or role permissions.")
        conn.rollback()
        print("Connected to the private schema with the restricted app role.")
        if args.test_write:
            test_write(conn)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Driver error messages may contain private connection details.
        raise SystemExit(f"Supabase check failed ({type(exc).__name__}).") from None
