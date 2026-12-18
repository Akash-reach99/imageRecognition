"""Image Suite application and extension initialization."""

from pathlib import Path

from flask import Flask
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_mail import Mail
from flask_sqlalchemy import SQLAlchemy

from .config import Config, ROOT

app = Flask(__name__, root_path=str(ROOT), instance_path=str(ROOT / "instance"))
app.config.from_object(Config)
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "info"
mail = Mail(app)

for folder in ("UPLOAD_FOLDER", "PROCESSED_FOLDER", "GENERATED_FOLDER"):
    Path(app.config[folder]).mkdir(parents=True, exist_ok=True)

# Register views after initializing extensions to keep existing endpoint names.
from . import models, routes, security
from .history_db import initialize_db


def initialize():
    initialize_db()
    with app.app_context():
        db.create_all()
