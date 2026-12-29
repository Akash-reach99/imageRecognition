import json
from datetime import datetime

from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import app
from app.history_db import get_db_connection
from app.services.media import display_name
from app.services.storage import ScanStorageUnavailable, delete_records


@app.route("/history")
@login_required
def history():
    search_query = request.args.get("search", "").strip()
    records = []
    conn = get_db_connection()
    if conn:
        try:
            # Always filter by current user
            params = [current_user.id]

            # --- Check for special search term ---
            if search_query.lower() == "ai generated":
                base_query = "SELECT h.id, h.filename, h.predictions, h.upload_timestamp FROM upload_history h"
                base_query += " WHERE h.user_id = ? AND h.predictions LIKE ?"
                params.append('%"source": "generation%')
                base_query += " ORDER BY h.upload_timestamp DESC"

            # --- Existing tag search logic ---
            elif search_query:
                tags = [tag.strip().lower() for tag in search_query.split(",") if tag.strip()]
                if tags:
                    placeholders = ",".join("?" for _ in tags)
                    base_query = "SELECT h.id, h.filename, h.predictions, h.upload_timestamp FROM upload_history h"
                    base_query += f" WHERE h.user_id = ? AND h.id IN (SELECT t.image_id FROM image_tags t WHERE t.tag_name IN ({placeholders}) GROUP BY t.image_id HAVING COUNT(DISTINCT t.tag_name) = ?)"
                    params.extend(tags)
                    params.append(len(tags))
                    base_query += " ORDER BY h.upload_timestamp DESC"
                else:
                    # Search was empty or just commas
                    base_query = "SELECT h.id, h.filename, h.predictions, h.upload_timestamp FROM upload_history h WHERE h.user_id = ? ORDER BY h.upload_timestamp DESC"

            # --- Default: No search ---
            else:
                base_query = "SELECT h.id, h.filename, h.predictions, h.upload_timestamp FROM upload_history h WHERE h.user_id = ? ORDER BY h.upload_timestamp DESC"

            cursor = conn.execute(base_query, params)
            for record_row in cursor.fetchall():
                record = dict(record_row, filename=display_name(record_row))
                try:
                    record["predictions_json"] = json.loads(record["predictions"])
                    record["predictions_str"] = record["predictions"]
                except (json.JSONDecodeError, TypeError):
                    record["predictions_json"] = {"error": "Could not parse prediction data."}
                    record["predictions_str"] = json.dumps({"error": "Could not parse."})
                ts_str = record.get("upload_timestamp")
                if isinstance(ts_str, str) and ts_str:
                    record["upload_timestamp"] = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")

                tag_cursor = conn.execute(
                    "SELECT tag_name, source FROM image_tags WHERE image_id = ? ORDER BY source, tag_name",
                    (record["id"],),
                )
                record["tags"] = tag_cursor.fetchall()
                records.append(record)
        except Exception as e:
            print(f"[ERROR] Failed to search history: {e}")
        finally:
            conn.close()
    return render_template("history.html", records=records, search_query=search_query)


@app.route("/history/<int:record_id>")
@login_required
def history_detail(record_id):
    conn = get_db_connection()
    try:
        # Fetch the specific record for the current user
        cursor = conn.execute(
            "SELECT h.id, h.filename, h.predictions, h.upload_timestamp FROM upload_history h WHERE h.id = ? AND h.user_id = ?",
            (record_id, current_user.id),
        )
        row = cursor.fetchone()

        if not row:
            flash("Record not found or access denied.", "danger")
            return redirect(url_for("history"))

        record = dict(row, filename=display_name(row))

        # Parse predictions
        try:
            record["predictions_json"] = json.loads(record["predictions"])
        except (json.JSONDecodeError, TypeError):
            record["predictions_json"] = {"error": "Could not parse prediction data."}

        # Parse timestamp
        ts_str = record.get("upload_timestamp")
        if isinstance(ts_str, str) and ts_str:
            record["upload_timestamp"] = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")

        # Fetch tags
        tag_cursor = conn.execute(
            "SELECT tag_name, source, confidence FROM image_tags WHERE image_id = ? ORDER BY source, tag_name",
            (record["id"],),
        )
        record["tags"] = tag_cursor.fetchall()

        return render_template("history_detail.html", item=record)

    except Exception as e:
        print(f"[ERROR] Failed to load history detail: {e}")
        flash("An error occurred while loading details.", "danger")
        return redirect(url_for("history"))
    finally:
        conn.close()


def delete_selection(ids, single=False):
    if ids is not None and (
        not isinstance(ids, list) or not ids or any(not str(i).isdecimal() for i in ids)
    ):
        return jsonify(error="Select valid history items."), 400
    try:
        deleted, size = delete_records(current_user.id, ids)
    except ScanStorageUnavailable:
        return jsonify(error="Scan storage unavailable. Refresh history and retry deletion."), 503
    except Exception:
        app.logger.exception("History cleanup failed")
        return jsonify(error="Cleanup incomplete. Refresh history and retry."), 500
    if single and not deleted:
        return jsonify(error="Record not found"), 404
    return jsonify(
        success=True,
        status="success",
        deleted=deleted,
        freed_mb=round(size / (1024 * 1024), 2),
        message=f"Deleted {deleted} history entries.",
    )


@app.route("/history/delete", methods=["POST"])
@app.route("/delete_history", methods=["POST"], endpoint="delete_history_entry")
@login_required
def delete_history_item():
    return delete_selection([request.get_json().get("id")], single=True)


@app.route("/delete_history_bulk", methods=["POST"])
@app.route("/api/storage/delete_selected", methods=["POST"], endpoint="storage_delete_selected")
@login_required
def delete_history_bulk():
    return delete_selection(request.get_json().get("ids") or [])


@app.route("/clear_all_history", methods=["POST"])
@login_required
def clear_all_history():
    return delete_selection(None)
