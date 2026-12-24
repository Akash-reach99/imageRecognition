from io import BytesIO

from flask import abort, request, send_file, url_for
from flask_login import login_required

from app import app
from app.services import cloudinary_helper
from app.services.media import owned_source


@app.before_request
def restrict_static():
    # Old installations still have private media under static/. Only expose UI assets.
    if request.endpoint == "static":
        name = request.view_args["filename"]
        parts = name.split("/")
        public_images = {
            "lake.svg",
            "showcase/alpine-drive.jpg",
            "showcase/tool-scenes.jpg",
            "showcase/alpine-cutout.png",
            "showcase/assignment.png",
        }
        if name not in public_images and (
            parts[0] not in {"css", "js", "vendor"}
            or any(part in {"", ".", ".."} or part.endswith((" ", ".")) for part in parts)
            or "\\" in name
            or ":" in name
        ):
            abort(404)


@app.after_request
def prevent_private_caching(response):
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def serve_image(kind, filename):
    path, cloud = owned_source(kind, filename)
    if path:
        return send_file(path, conditional=False, etag=False)
    image = cloudinary_helper.fetch_image(cloud) if cloud else None
    if not image:
        abort(404)
    data, content_type = image
    return send_file(BytesIO(data), mimetype=content_type, conditional=False, etag=False)


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    return serve_image("uploads", filename)


@app.route("/processed/<path:filename>")
@login_required
def processed_file(filename):
    return serve_image("processed", filename)


@app.route("/generated/<path:filename>")
@login_required
def generated_file(filename):
    return serve_image("generated", filename)


@app.template_global()
def history_image_url(filename, generated):
    return url_for("generated_file" if generated else "uploaded_file", filename=filename)
