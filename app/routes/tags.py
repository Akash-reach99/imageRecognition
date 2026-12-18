import re

from flask import jsonify, request
from flask_login import current_user, login_required

from app import app
from app.history_db import get_db_connection


@app.route("/add_custom_tag", methods=["POST"])
@login_required
def add_tag_from_analyzer():
    """Add a custom tag from the analyzer page using filename."""
    data = request.get_json()
    filename = data.get("filename", "").strip()
    tag_name = data.get("tag", "").strip().lower()

    if not filename or not tag_name:
        return jsonify({"success": False, "error": "Missing filename or tag"}), 400

    # Validate tag name (alphanumeric, spaces, hyphens only)
    if not re.match(r"^[a-z0-9\s\-]+$", tag_name):
        return jsonify(
            {
                "success": False,
                "error": "Invalid tag name. Use only letters, numbers, spaces, and hyphens.",
            }
        ), 400

    if len(tag_name) > 30:
        return jsonify({"success": False, "error": "Tag name too long (max 30 characters)."}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({"success": False, "error": "Database connection failed"}), 500

    try:
        # Find the history record by filename for the current user
        record = conn.execute(
            "SELECT id FROM upload_history WHERE filename = ? AND user_id = ?",
            (filename, current_user.id),
        ).fetchone()

        if not record:
            return jsonify({"success": False, "error": "Record not found"}), 404

        history_id = record["id"]

        # Check if tag already exists for this image
        existing = conn.execute(
            "SELECT id FROM image_tags WHERE image_id = ? AND tag_name = ?", (history_id, tag_name)
        ).fetchone()

        if existing:
            return jsonify({"success": True, "message": "Tag already exists", "tag_name": tag_name})

        # Insert the new tag
        conn.execute(
            "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
            (history_id, tag_name, "user", None),
        )
        conn.commit()

        return jsonify({"success": True, "tag_name": tag_name})
    except Exception as e:
        print(f"[ERROR] Failed to add custom tag from analyzer: {e}")
        return jsonify({"success": False, "error": "Failed to add tag"}), 500
    finally:
        conn.close()


@app.route("/history/add_tag", methods=["POST"])
@login_required
def add_custom_tag():
    """Add a custom tag to an image in the user's history."""
    data = request.get_json()
    history_id = data.get("history_id")
    tag_name = data.get("tag_name", "").strip().lower()

    if not history_id or not tag_name:
        return jsonify({"success": False, "error": "Missing history_id or tag_name"}), 400

    # Validate tag name (alphanumeric, spaces, hyphens only)
    if not re.match(r"^[a-z0-9\s\-]+$", tag_name):
        return jsonify(
            {
                "success": False,
                "error": "Invalid tag name. Use only letters, numbers, spaces, and hyphens.",
            }
        ), 400

    if len(tag_name) > 30:
        return jsonify({"success": False, "error": "Tag name too long (max 30 characters)."}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({"success": False, "error": "Database connection failed"}), 500

    try:
        # Verify the record belongs to the current user
        record = conn.execute(
            "SELECT id FROM upload_history WHERE id = ? AND user_id = ?",
            (history_id, current_user.id),
        ).fetchone()

        if not record:
            return jsonify({"success": False, "error": "Record not found"}), 404

        # Check if tag already exists for this image
        existing = conn.execute(
            "SELECT id FROM image_tags WHERE image_id = ? AND tag_name = ?", (history_id, tag_name)
        ).fetchone()

        if existing:
            return jsonify({"success": False, "error": "Tag already exists"}), 400

        # Insert the new tag
        conn.execute(
            "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
            (history_id, tag_name, "user", None),
        )
        conn.commit()

        return jsonify({"success": True, "tag_name": tag_name})
    except Exception as e:
        print(f"[ERROR] Failed to add custom tag: {e}")
        return jsonify({"success": False, "error": "Failed to add tag"}), 500
    finally:
        conn.close()


@app.route("/get_custom_tags/<filename>", methods=["GET"])
@login_required
def get_custom_tags(filename):
    """Fetch all custom tags for an image by filename."""
    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "Database connection failed"}), 500

    try:
        # Find the history record by filename for the current user
        record = conn.execute(
            "SELECT id FROM upload_history WHERE filename = ? AND user_id = ?",
            (filename, current_user.id),
        ).fetchone()

        if not record:
            return jsonify({"custom_tags": []})

        history_id = record["id"]

        # Get all tags for this image where source is 'user' (custom tags)
        tags = conn.execute(
            "SELECT tag_name FROM image_tags WHERE image_id = ? AND source = 'user'", (history_id,)
        ).fetchall()

        tag_names = [tag["tag_name"] for tag in tags]

        return jsonify({"custom_tags": tag_names})
    except Exception as e:
        print(f"[ERROR] Failed to get custom tags: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()
