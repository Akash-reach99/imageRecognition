from contextlib import closing

from flask import render_template
from flask_login import current_user, login_required

from app import app
from app.history_db import get_db_connection, is_generated
from app.services.media import display_name


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/dashboard")
@login_required
def dashboard():
    """Show tools and the current user’s last four images."""
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            "SELECT id, filename, upload_timestamp, predictions FROM upload_history "
            "WHERE user_id = ? ORDER BY id DESC LIMIT 4",
            (current_user.id,),
        ).fetchall()
    recent = [
        dict(row, filename=display_name(row), generated=is_generated(row["predictions"]))
        for row in rows
    ]
    return render_template("dashboard.html", recent=recent)


@app.route("/analyzer")
@login_required
def analyzer():
    return render_template("analyzer.html")


@app.route("/palette_generator")
@login_required
def palette_generator():
    return render_template("palette.html")


@app.route("/generate")
@login_required
def generate():
    return render_template("generate.html")


@app.route("/edit")
@login_required
def edit():
    return render_template("edit.html")
