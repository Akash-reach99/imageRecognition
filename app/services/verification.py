"""Issue and redeem short-lived codes for registration and passwordless login."""

import hmac
import logging
import secrets
from datetime import timedelta

from flask_mail import Message
from sqlalchemy.exc import SQLAlchemyError

from app import app, db, mail
from app.auth_log import auth_event, mail_failure
from app.models import PendingVerification, utc_now


def _digest(token, code):
    return hmac.digest(app.secret_key.encode(), f"{token}:{code}".encode(), "sha256").hex()


def issue_code(purpose, email, *, user_id=None, username=None, password_hash=None):
    """Return an opaque reference. Failed mail delivery never activates the new code."""
    token = secrets.token_urlsafe(32)
    code = str(100000 + secrets.randbelow(900000))
    auth_event("code_generated")
    subject = "Verify Registration" if purpose == "register" else "Your Login OTP"
    message = Message(subject, recipients=[email])
    message.body = f"Your verification code is: {code}\nIt expires in 10 minutes."
    try:
        mail.send(message)
    except Exception as exc:
        mail_failure(exc)
        return None
    # SMTP acceptance doesn't confirm delivery to the recipient's inbox.
    auth_event("mail_suppressed" if app.extensions["mail"].suppress else "smtp_accepted")

    now = utc_now()
    try:
        PendingVerification.query.filter(
            (PendingVerification.expires_at <= now)
            | ((PendingVerification.email == email) & (PendingVerification.purpose == purpose))
        ).delete(synchronize_session=False)
        db.session.add(
            PendingVerification(
                id=token,
                purpose=purpose,
                email=email,
                digest=_digest(token, code),
                expires_at=now + timedelta(minutes=10),
                user_id=user_id,
                username=username,
                password_hash=password_hash,
            )
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        auth_event("verification_store_failed", level=logging.ERROR)
        return None
    auth_event("verification_pending")
    return token


def redeem_code(purpose, token, code):
    """Reserve one attempt atomically, even if two requests arrive together."""
    claim = (
        db.update(PendingVerification)
        .where(
            PendingVerification.id == token,
            PendingVerification.purpose == purpose,
            PendingVerification.expires_at > utc_now(),
            PendingVerification.attempts_left > 0,
        )
        .values(attempts_left=PendingVerification.attempts_left - 1)
        .returning(PendingVerification)
        .execution_options(populate_existing=True)
    )
    pending = db.session.execute(claim).scalar_one_or_none()
    if pending is None:
        db.session.rollback()
        auth_event("verification_unavailable")
        return None
    valid = hmac.compare_digest(pending.digest, _digest(token, code))
    if valid or pending.attempts_left == 0:
        db.session.delete(pending)
    db.session.commit()
    auth_event("code_verified" if valid else "code_rejected")
    return pending if valid else None
