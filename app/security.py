"""Request safeguards for the local Flask server."""

import secrets
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from flask import flash, jsonify, render_template, request, session

from app import app
from app.auth_log import auth_event

_limits = {"login": 12, "register": 5, "verify_registration": 5, "verify_otp": 5, "edit_ai": 5}
_attempts = {}
_lock = Lock()
_forms = {
    "login": "login.html",
    "register": "register.html",
    "verify_registration": "verify_register.html",
    "verify_otp": "verify_otp.html",
}


def _blocked(message, status):
    if request.endpoint in _forms and request.accept_mimetypes.best == "text/html":
        flash(message, "danger")
        return app.make_response((render_template(_forms[request.endpoint]), status))
    return app.make_response((jsonify(error=message), status))


def _retry_after(action, limit):
    now = monotonic()
    with _lock:
        for key in list(_attempts):
            if _attempts[key][-1] <= now - 300:
                del _attempts[key]
        attempts = _attempts.setdefault((request.remote_addr, action), deque())
        while attempts and attempts[0] <= now - 300:
            attempts.popleft()
        if len(attempts) >= limit:
            return ceil(300 - (now - attempts[0]))
        attempts.append(now)
    return 0


@app.template_global()
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


@app.before_request
def protect_requests():
    # Discard pending credentials from cookies issued by the previous login flow.
    session.pop("register_data", None)
    session.pop("otp_user_id", None)
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    if request.endpoint == "edit_ai":
        # Limit the preview before the CSRF form fallback can parse the upload.
        request.max_content_length = min(app.config["MAX_CONTENT_LENGTH"], 1024 * 1024)
        if (request.content_length or 0) > request.max_content_length:
            return _blocked("AI edit previews must fit within 1 MB.", 413)
    provided = request.headers.get("X-CSRF-Token") or request.form.get("_csrf", "")
    expected = session.get("_csrf")
    if not expected or not provided.isascii() or not secrets.compare_digest(expected, provided):
        if request.endpoint in _forms:
            auth_event("csrf_rejected")
        return _blocked("Session expired. Reload the page and try again.", 400)
    if request.endpoint not in _limits:
        return
    limit = _limits[request.endpoint]
    action = request.endpoint
    if action == "login" and request.form.get("login_type") == "otp":
        action, limit = "send_otp", 5
    wait = _retry_after(action, limit)
    if wait:
        if request.endpoint in _forms:
            auth_event("rate_limited")
        response = _blocked(f"Too many attempts. Please wait {wait} seconds and try again.", 429)
        response.headers["Retry-After"] = str(wait)
        return response
