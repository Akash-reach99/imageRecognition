"""Image Suite application and extension initialization."""

from pathlib import Path

from flask import Flask
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_mail import Mail
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event

from .config import Config, ROOT

app = Flask(__name__, root_path=str(ROOT), instance_path=str(ROOT / "instance"))
app.config.from_object(Config)
db = SQLAlchemy(app)


def _use_private_schema(connection):
    # Transaction-local so the schema cannot leak into another pooler session.
    connection.exec_driver_sql("SET LOCAL search_path TO image_suite")


if app.config["CLOUD_DATABASE"]:
    with app.app_context():
        event.listen(db.engine, "begin", _use_private_schema)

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
    if app.config["CLOUD_DATABASE"]:
        # The runtime role cannot create tables. Provision them with the migration.
        with app.app_context(), db.engine.connect() as connection:
            connection.exec_driver_sql('SELECT id FROM "user" LIMIT 0')
            connection.exec_driver_sql("SELECT id FROM upload_history LIMIT 0")
            connection.exec_driver_sql("SELECT url FROM history_media LIMIT 0")
            connection.exec_driver_sql("SELECT cloud_url FROM standalone_media LIMIT 0")
        return
    initialize_db()
    with app.app_context():
        db.create_all()
