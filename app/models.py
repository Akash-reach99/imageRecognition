from datetime import UTC, datetime

from flask_login import UserMixin

from app import bcrypt, db, login_manager


def utc_now():
    """The existing PostgreSQL columns store UTC without timezone metadata."""
    return datetime.now(UTC).replace(tzinfo=None)


class User(db.Model, UserMixin):
    """User Model for PostgreSQL Database."""

    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=True)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    # Legacy columns retained for database compatibility. New codes use PendingVerification.
    otp_secret = db.Column(db.String(6), nullable=True)
    otp_expiry = db.Column(db.DateTime, nullable=True)

    def set_password(self, password):
        """Hashes and sets the password."""
        if password:
            self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        """Checks the hashed password."""
        if not self.password_hash or not password:
            return False
        try:
            return bcrypt.check_password_hash(self.password_hash, password)
        except ValueError:
            # Some bcrypt versions reject overlong input or malformed legacy hashes.
            return False

    def __repr__(self):
        return f"<User {self.username}>"


class PendingVerification(db.Model):
    """Short-lived registration or passwordless login. The browser holds only the ID."""

    __tablename__ = "pending_verification"
    __table_args__ = (db.UniqueConstraint("purpose", "email"),)

    id = db.Column(db.String(64), primary_key=True)
    purpose = db.Column(db.String(12), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    digest = db.Column(db.String(64), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    attempts_left = db.Column(db.Integer, nullable=False, default=5)
    user_id = db.Column(db.Integer)
    username = db.Column(db.String(80))
    password_hash = db.Column(db.String(255))


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login callback to reload the user from session."""
    return db.session.get(User, int(user_id))
