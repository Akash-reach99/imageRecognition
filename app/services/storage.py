"""Remove user-owned history and associated local or remote media."""

import json
from contextlib import closing

from app import app
from app.history_db import get_db_connection
from app.services import cloudinary_helper
from app.services.media import local_path, ocr_storage_root, related_urls, valid_name


class ScanStorageUnavailable(OSError):
    """Preserve ownership while the private scan volume is offline."""


def remove_local(folder, name):
    if not valid_name(name):
        raise ValueError("Invalid media filename")
    path = local_path(folder, name)
    if not path:
        return 0
    size = path.stat().st_size
    path.unlink()
    return size


def history_size(folder, filename, info):
    size = info.get("storage_bytes")
    if isinstance(size, int) and size >= 0:
        return size
    path = local_path(folder, filename)
    return path.stat().st_size if path else 0


def remove_media(row, linked):
    try:
        info = json.loads(row["predictions"])
    except (ValueError, TypeError):
        info = {}
    if info.get("ocr_storage") == "private_disk" and not ocr_storage_root():
        raise ScanStorageUnavailable("Private scan storage is unavailable")
    filename = row["filename"]
    size = 0
    cloud_url = filename if filename.startswith("https://") else row["cloud_url"]
    for asset in linked:
        if not cloudinary_helper.delete_image(asset["url"]):
            raise OSError("Related cloud deletion failed")
    if cloud_url and not cloudinary_helper.delete_image(cloud_url):
        raise OSError("Cloud deletion failed")
    if not filename.startswith("https://"):
        folder = "generated" if "generation" in info.get("source", "") else "uploads"
        size += remove_local(folder, filename)
    for url in related_urls(info):
        if isinstance(url, str) and url.startswith("/processed/"):
            size += remove_local("processed", url.removeprefix("/processed/"))
    return info.get("storage_bytes", size)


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
            linked = []
            if app.config["REQUIRE_CLOUD_MEDIA"]:
                linked = conn.execute(
                    "SELECT url FROM history_media WHERE image_id=?", (row["id"],)
                ).fetchall()
            size += remove_media(row, linked)
            with conn:
                conn.execute("DELETE FROM image_tags WHERE image_id = ?", (row["id"],))
                conn.execute(
                    "DELETE FROM upload_history WHERE id = ? AND user_id = ?", (row["id"], user_id)
                )
            count += 1
    return count, size


def delete_account_media(user_id):
    """Remove hosted files before PostgreSQL cascades away their references."""
    if not app.config["REQUIRE_CLOUD_MEDIA"]:
        return
    delete_records(user_id, None)
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            "SELECT folder, filename, cloud_url FROM standalone_media WHERE user_id=?", (user_id,)
        ).fetchall()
    for row in rows:
        if row["cloud_url"] and not cloudinary_helper.delete_image(row["cloud_url"]):
            raise OSError("Editor image deletion failed")
        remove_local(row["folder"], row["filename"])
