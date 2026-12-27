"""Resolve image references only within the signed-in user's media."""

import json
import re
from contextlib import closing
from pathlib import Path

from flask import abort, g
from flask_login import current_user

from app import app
from app.history_db import get_db_connection, is_generated
from app.services import cloudinary_helper

FOLDERS = {
    "uploads": "UPLOAD_FOLDER",
    "generated": "GENERATED_FOLDER",
    "processed": "PROCESSED_FOLDER",
}


def display_name(row):
    # Older versions used the full Cloudinary URL as the history filename.
    return f"cloud-{row['id']}" if row["filename"].startswith("https://") else row["filename"]


def valid_name(name):
    return (
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", name)
        and not name.endswith(".")
    )


def media_roots(kind):
    root = Path(app.config[FOLDERS[kind]])
    roots = [root]
    if root == Path(app.instance_path) / "media" / kind:
        roots.append(Path(app.static_folder) / kind)
    return roots


def local_path(kind, name):
    if not valid_name(name):
        return None
    for folder in media_roots(kind):
        path = folder / name
        if path.is_file() and not path.is_symlink() and path.resolve().parent == folder.resolve():
            return path
    return None


def save_cloud_link(cursor, image_id, url):
    if url:
        cursor.execute("INSERT INTO cloud_assets(image_id,url) VALUES (?,?)", (image_id, url))


def register_standalone(kind, name):
    """Editor and palette results have no parent history record."""
    with closing(get_db_connection()) as conn, conn:
        conn.execute(
            "INSERT INTO standalone_media(folder,filename,user_id) VALUES (?,?,?)",
            (kind, name, current_user.id),
        )


def related_urls(info):
    # Only these fields contain server-created image paths. Prompts, tags and
    # questions can contain arbitrary text, including other users' filenames.
    if not isinstance(info, dict):
        return
    yield info.get("init_image_url")
    ocr = info.get("ocr")
    if isinstance(ocr, dict):
        yield ocr.get("annotated_image_url")
    results = info.get("yolo")
    if isinstance(results, dict):
        for result in results.values():
            if isinstance(result, dict):
                for key in ("mask_url", "plot_url", "processed_image_url"):
                    yield result.get(key)


def _owns_related(conn, kind, name):
    if conn.execute(
        "SELECT 1 FROM standalone_media WHERE folder=? AND filename=? AND user_id=?",
        (kind, name, current_user.id),
    ).fetchone():
        return True
    url = f"/{kind}/{name}"
    rows = conn.execute(
        "SELECT predictions FROM upload_history WHERE user_id=? AND predictions LIKE ?",
        (current_user.id, "%" + name + "%"),
    )
    for row in rows:
        try:
            if url in related_urls(json.loads(row["predictions"])):
                return True
        except (ValueError, TypeError):
            continue
    return False


def owned_source(kind, name, *, primary_only=False):
    """Return a local path or private cloud reference after authorizing the owner."""
    if kind not in FOLDERS or not valid_name(name):
        abort(404)
    with closing(get_db_connection()) as conn:
        if kind in ("uploads", "generated"):
            alias = re.fullmatch(r"cloud-([1-9][0-9]{0,17})", name)
            query = """SELECT h.id,h.filename,h.predictions,c.url FROM upload_history h
                       LEFT JOIN cloud_assets c ON c.image_id=h.id WHERE h.user_id=? AND """
            query += "h.id=?" if alias else "h.filename=?"
            row = conn.execute(query, (current_user.id, alias[1] if alias else name)).fetchone()
            if (
                row
                and display_name(row) == name
                and is_generated(row["predictions"]) == (kind == "generated")
            ):
                if alias:
                    return None, row["filename"]
                return local_path(kind, name), row["url"]
        if not primary_only and kind != "generated" and _owns_related(conn, kind, name):
            return local_path(kind, name), None
    abort(404)


def request_path(kind, name, *, primary_only=False):
    path, cloud = owned_source(kind, name, primary_only=primary_only)
    if path:
        return str(path)
    if cloud:
        downloaded = cloudinary_helper.download_to_temp(cloud)
        if downloaded:
            g.setdefault("temporary_media", []).append(Path(downloaded))
            return downloaded
    abort(404)


@app.teardown_request
def cleanup_downloads(error):
    for path in g.pop("temporary_media", []):
        path.unlink(missing_ok=True)
