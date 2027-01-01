from contextlib import closing

from flask import jsonify, render_template, url_for
from flask_login import current_user, login_required

from app import app
from app.history_db import get_db_connection, is_generated
from app.services import cloudinary_helper
from app.services.media import display_name


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


def _recent_images():
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            "SELECT id, filename, CAST(upload_timestamp AS TEXT) AS upload_timestamp, predictions "
            "FROM upload_history WHERE user_id = ? ORDER BY id DESC LIMIT 4",
            (current_user.id,),
        ).fetchall()
    return [
        dict(row, filename=display_name(row), generated=is_generated(row["predictions"]))
        for row in rows
    ]


@app.get("/api/recent-images")
@login_required
def recent_images():
    """Offer the signed-in user's recent images through the protected media routes."""
    return jsonify(
        [
            dict(
                url=url_for(
                    "generated_file" if item["generated"] else "uploaded_file",
                    filename=item["filename"],
                ),
                label=("Generation" if item["generated"] else "Analysis") + f" #{item['id']}",
            )
            for item in _recent_images()
        ]
    )


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", recent=_recent_images())


@app.route("/analyzer")
@login_required
def analyzer():
    return render_template("analyzer.html", cloud_enabled=cloudinary_helper.is_enabled())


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
    return render_template("generate.html")
