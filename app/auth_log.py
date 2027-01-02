"""Authentication events contain only server-defined labels and a per-request ID."""

import logging
import secrets
import smtplib
import ssl

from flask import g, has_request_context, request

from app import app

logger = app.logger.getChild("auth")
logger.setLevel(logging.INFO)


def auth_event(event, *, level=logging.INFO):
    # Never use client headers, session IDs, addresses or provider replies as log fields.
    route, trace = "internal", "-"
    if has_request_context():
        route = request.endpoint
        if "auth_trace" not in g:
            g.auth_trace = secrets.token_hex(6)
        trace = g.auth_trace
    logger.log(level, "[AUTH] %s event=%s trace=%s", route, event, trace)


def mail_failure(exc):
    categories = (
        (smtplib.SMTPAuthenticationError, "authentication"),
        (smtplib.SMTPRecipientsRefused, "recipient_refused"),
        (smtplib.SMTPSenderRefused, "sender_refused"),
        (smtplib.SMTPDataError, "message_refused"),
        (smtplib.SMTPServerDisconnected, "disconnected"),
        (smtplib.SMTPException, "protocol"),
        (ssl.SSLError, "tls"),
        (TimeoutError, "timeout"),
        (OSError, "connection"),
    )
    reason = next((name for kind, name in categories if isinstance(exc, kind)), "unexpected")
    code = getattr(exc, "smtp_code", None)
    if type(code) is int and 400 <= code <= 599:
        reason += f" smtp_status={code}"
    auth_event("mail_failed reason=" + reason, level=logging.WARNING)
