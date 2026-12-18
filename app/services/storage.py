"""Remove user-owned history and associated local or remote media."""

import json
from contextlib import closing

from app.history_db import get_db_connection
from app.services import cloudinary_helper
from app.services.media import local_path, related_urls, valid_name


def remove_local(folder, name):
    if not valid_name(name):
        raise ValueError("Invalid media filename")
    path = local_path(folder, name)
    if not path:
        return 0
    size = path.stat().st_size
    path.unlink()
    return size


def remove_media(row):
    try:
        info = json.loads(row["predictions"])
    except (ValueError, TypeError):
        info = {}
    filename = row["filename"]
    size = 0
    cloud_url = filename if filename.startswith("https://") else row["cloud_url"]
    if cloud_url and not cloudinary_helper.delete_image(cloud_url):
        raise OSError("Cloud deletion failed")
    if not filename.startswith("https://"):
        folder = "generated" if "generation" in info.get("source", "") else "uploads"
        size += remove_local(folder, filename)
    for url in related_urls(info):
        if isinstance(url, str) and url.startswith("/processed/"):
            size += remove_local("processed", url.removeprefix("/processed/"))
    return size


def delete_records(user_id, ids):
    """An explicit None selects every record owned by this user."""
    sql = """SELECT id, filename, predictions, (SELECT url FROM cloud_assets WHERE image_id=upload_history.id) AS cloud_url FROM upload_history WHERE user_id = ?"""
    params = [user_id]
    if ids is not None:
        sql += " AND id IN (" + ",".join("?" for _ in ids) + ")"
        params.extend(ids)
    count = size = 0
    with closing(get_db_connection()) as conn:
        rows = conn.execute(sql, params).fetchall()
        for row in rows:
            size += remove_media(row)
            with conn:
                conn.execute("DELETE FROM image_tags WHERE image_id = ?", (row["id"],))
                conn.execute(
                    "DELETE FROM upload_history WHERE id = ? AND user_id = ?", (row["id"], user_id)
                )
            count += 1
    return count, size
