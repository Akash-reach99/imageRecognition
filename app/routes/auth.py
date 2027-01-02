"""Password and email verification routes."""

import logging
import re
import secrets

from flask import flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import SQLAlchemyError

from app import app, bcrypt, db
from app.auth_log import auth_event
from app.models import User
from app.services.verification import issue_code, redeem_code

LOGIN_DESTINATIONS = (
    "dashboard",
    "analyzer",
    "palette_generator",
    "generate",
    "history",
    "storage",
    "edit",
    "admin_panel",
)


def _sign_in(user):
    # Drop any pre-login state, including the old CSRF token and pending verifications.
    session.clear()
    login_user(user, remember=True)
    auth_event("signed_in")
    flash("Logged in successfully!", "success")
    destination = request.args.get("next")
    if destination in {url_for(name) for name in LOGIN_DESTINATIONS}:
        return redirect(destination)
    return redirect(url_for("dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        login_type = request.form.get("login_type")
        if login_type == "password":
            auth_event("password_login_requested")
            identifier = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = User.query.filter(
                (User.username == identifier) | (User.email == identifier)
            ).first()
            if user and user.check_password(password):
                return _sign_in(user)
            auth_event("password_login_rejected")
            flash("Login failed. Check username and password.", "danger")
        elif login_type == "otp":
            auth_event("otp_login_requested")
            email = request.form.get("email_otp", "").strip()
            user = User.query.filter_by(email=email).first()
            token = None
            if user and not user.email.lower().endswith(".invalid"):
                token = issue_code("login", user.email, user_id=user.id)
            else:
                auth_event("otp_skipped_no_eligible_account")
            # Use the same next page even if the address doesn't have an account.
            session["login_token"] = token or secrets.token_urlsafe(32)
            return redirect(url_for("verify_otp", next=request.args.get("next")))
    return render_template("login.html")


@app.route("/verify_otp", methods=["GET", "POST"])
def verify_otp():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    token = session.get("login_token")
    if not token:
        return redirect(url_for("login"))

    if request.method == "POST":
        pending = redeem_code("login", token, request.form.get("otp", "").strip())
        if pending:
            user = db.session.get(User, pending.user_id)
            if user and user.email == pending.email:
                return _sign_in(user)
        flash("Invalid or expired code. Try again or request a new code.", "danger")
    return render_template("verify_otp.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        auth_event("registration_requested")
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if (
            not username
            or len(username) > 80
            or not password
            or len(email) > 120
            or not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", email)
        ):
            auth_event("registration_invalid")
            flash("Enter a username, valid email address and password.", "danger")
            return redirect(url_for("register"))
        if len(password.encode("utf-8")) > 72:
            auth_event("registration_invalid")
            flash("Please use a password of at most 72 UTF-8 bytes.", "danger")
            return redirect(url_for("register"))
        existing = User.query.filter(
            (User.username.in_([username, email])) | (User.email.in_([username, email]))
        ).first()
        if existing:
            auth_event("registration_conflict")
            flash("Username or email already exists.", "danger")
            return redirect(url_for("register"))

        token = issue_code(
            "register",
            email,
            username=username,
            password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
        )
        if not token:
            flash("Could not start verification. Please try again later.", "danger")
            return redirect(url_for("register"))
        session["register_token"] = token
        return redirect(url_for("verify_registration"))
    return render_template("register.html")


@app.route("/verify_registration", methods=["GET", "POST"])
def verify_registration():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    token = session.get("register_token")
    if not token:
        return redirect(url_for("register"))
    if request.method == "POST":
        pending = redeem_code("register", token, request.form.get("otp", "").strip())
        if pending:
            session.pop("register_token", None)
            user = User(
                username=pending.username, email=pending.email, password_hash=pending.password_hash
            )
            try:
                db.session.add(user)
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                auth_event("account_store_failed", level=logging.ERROR)
                flash("Could not create your account. Please register again.", "danger")
                return redirect(url_for("register"))
            auth_event("account_created")
            flash("Account created successfully! You can now log in.", "success")
            return redirect(url_for("login"))
        flash("Invalid or expired code. Try again or restart registration.", "danger")
    return render_template("verify_register.html")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))
