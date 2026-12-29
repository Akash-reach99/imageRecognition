"""Resolve image references only within the signed-in user's media."""

import json
import re
from contextlib import ExitStack, closing
from pathlib import Path
from shutil import copyfileobj

from flask import abort, g, jsonify
from flask_login import current_user
from werkzeug.exceptions import NotFound, ServiceUnavailable

from app import app
from app.history_db import get_db_connection, insert_history, is_generated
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
    if kind in ("uploads", "processed") and app.config["REQUIRE_CLOUD_MEDIA"]:
        scans = ocr_storage_root()
        if scans:
            roots.insert(0, scans / kind)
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


class MediaStorageError(ServiceUnavailable):
    """A hosted request could not save its private media."""


@app.errorhandler(MediaStorageError)
def media_storage_error(error):
    return jsonify(error=error.description), 503


def require_media_storage():
    if app.config["REQUIRE_CLOUD_MEDIA"] and not cloudinary_helper.is_enabled():
        raise MediaStorageError("Private image storage is unavailable. Please try again later.")


def ocr_storage_root():
    """Only use an explicitly provisioned private volume, separate from scratch files."""
    configured = app.config.get("OCR_STORAGE_DIR")
    if not configured or not Path(configured).is_absolute():
        return None
    try:
        root = Path(configured).resolve(strict=True)
        if root.is_relative_to(Path(app.static_folder).resolve()):
            return None
        for setting in FOLDERS.values():
            if root.is_relative_to(Path(app.config[setting]).resolve()):
                return None
        for kind in ("uploads", "processed"):
            folder = root / kind
            if not folder.is_dir() or folder.resolve() != folder:
                return None
            if folder == Path(app.config[FOLDERS[kind]]).resolve():
                return None
        return root
    except (OSError, RuntimeError):
        return None


def require_ocr_storage():
    root = ocr_storage_root()
    if root is None:
        raise MediaStorageError("Private scan storage is unavailable. Please try again later.")
    return root


def _store_scan(rollback, files):
    root = require_ocr_storage()
    size = 0
    try:
        for kind, name in files:
            source = Path(app.config[FOLDERS[kind]]) / name
            target = root / kind / name
            with source.open("rb") as src, target.open("xb") as dst:
                rollback.callback(target.unlink, missing_ok=True)
                copyfileobj(src, dst)
                size += dst.tell()
    except OSError as exc:
        raise MediaStorageError("Could not save the scan. Please try again later.") from exc
    return size


def _discard_upload(url):
    if not cloudinary_helper.delete_image(url):
        app.logger.error("Could not clean up an uncommitted image upload.")


def _upload(rollback, kind, filename):
    path = Path(app.config[FOLDERS[kind]]) / filename
    url = cloudinary_helper.upload_image(str(path), folder=kind)
    if url:
        rollback.callback(_discard_upload, url)
    elif app.config["REQUIRE_CLOUD_MEDIA"]:
        raise MediaStorageError("Could not save the private image. Please try again later.")
    return url


def _related_files(info):
    for url in related_urls(info):
        if isinstance(url, str) and url.startswith(("/processed/", "/uploads/")):
            _, kind, name = url.split("/", 2)
            if valid_name(name):
                yield kind, name


def save_history_media(kind, filename, predictions, tags):
    """Finish all uploads before opening the DB transaction. Roll back partial batches."""
    with ExitStack() as rollback:
        url = None
        linked = []
        # OCR and combined scans stay on this server, including all derivatives.
        if "ocr" in predictions and app.config["REQUIRE_CLOUD_MEDIA"]:
            files = dict.fromkeys([(kind, filename), *_related_files(predictions)])
            predictions["storage_bytes"] = _store_scan(rollback, files)
            predictions["ocr_storage"] = "private_disk"
        elif "ocr" not in predictions:
            if app.config["REQUIRE_CLOUD_MEDIA"]:
                linked = list(dict.fromkeys(_related_files(predictions)))
            url = _upload(rollback, kind, filename)
        copies = [(folder, name, _upload(rollback, folder, name)) for folder, name in linked]
        if url and app.config["REQUIRE_CLOUD_MEDIA"]:
            predictions["storage_bytes"] = sum(
                (Path(app.config[FOLDERS[folder]]) / name).stat().st_size
                for folder, name in [(kind, filename), *linked]
            )
        with closing(get_db_connection()) as conn, conn:
            image_id = insert_history(conn, current_user.id, filename, predictions)
            save_cloud_link(conn, image_id, url)
            if copies:
                conn.executemany(
                    "INSERT INTO history_media (image_id, folder, filename, url) VALUES (?, ?, ?, ?)",
                    [(image_id, *copy) for copy in copies],
                )
            if tags:
                conn.executemany(
                    "INSERT INTO image_tags (image_id, tag_name, source, confidence) "
                    "VALUES (?, ?, ?, ?)",
                    [(image_id, *tag) for tag in tags],
                )
        rollback.pop_all()
        return image_id


def track_temporary(kind, name):
    """Only register newly created scratch files in the hosted media directory."""
    if app.config["REQUIRE_CLOUD_MEDIA"] and valid_name(name):
        path = Path(app.config[FOLDERS[kind]]) / name
        g.setdefault("temporary_media", set()).add(path)


def register_standalone(kind, name):
    """Editor and palette results have no parent history record."""
    with ExitStack() as rollback:
        url = None
        if kind == "processed" and app.config["REQUIRE_CLOUD_MEDIA"]:
            track_temporary(kind, name)
            url = _upload(rollback, kind, name)
        with closing(get_db_connection()) as conn, conn:
            if url:
                conn.execute(
                    "INSERT INTO standalone_media(folder,filename,user_id,cloud_url) VALUES (?,?,?,?)",
                    (kind, name, current_user.id, url),
                )
            else:
                conn.execute(
                    "INSERT INTO standalone_media(folder,filename,user_id) VALUES (?,?,?)",
                    (kind, name, current_user.id),
                )
        rollback.pop_all()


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
        if not primary_only and kind != "generated":
            if app.config["REQUIRE_CLOUD_MEDIA"]:
                params = (kind, name, current_user.id)
                row = conn.execute(
                    "SELECT m.url FROM history_media m JOIN upload_history h ON h.id=m.image_id "
                    "WHERE m.folder=? AND m.filename=? AND h.user_id=? "
                    "UNION ALL SELECT cloud_url AS url FROM standalone_media "
                    "WHERE folder=? AND filename=? AND user_id=?",
                    params + params,
                ).fetchone()
                if row:
                    return local_path(kind, name), row["url"]
            elif conn.execute(
                "SELECT 1 FROM standalone_media WHERE folder=? AND filename=? AND user_id=?",
                (kind, name, current_user.id),
            ).fetchone():
                return local_path(kind, name), None
            if _owns_related(conn, kind, name):
                return local_path(kind, name), None
    abort(404)


def request_path(kind, name, *, primary_only=False):
    path, cloud = owned_source(kind, name, primary_only=primary_only)
    if path:
        return str(path)
    if cloud:
        downloaded = cloudinary_helper.download_to_temp(cloud)
        if downloaded:
            g.setdefault("temporary_media", set()).add(Path(downloaded))
            return downloaded
    abort(404)


def optional_report_path(kind, name):
    """Missing secondary images should not prevent exporting the rest of a report."""
    try:
        return request_path(kind, name)
    except NotFound:
        return ""


@app.teardown_request
def cleanup_downloads(error):
    for path in g.pop("temporary_media", []):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            app.logger.warning("Could not remove temporary media.")
