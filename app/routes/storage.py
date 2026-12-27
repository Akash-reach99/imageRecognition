import json
from datetime import datetime

from flask import jsonify, render_template
from flask_login import current_user, login_required

from app import app
from app.history_db import get_db_connection
from app.routes.files import history_image_url
from app.services.media import display_name, local_path


@app.route("/storage")
@login_required
def storage():
    """Dedicated storage management page for the current user."""
    conn = get_db_connection()
    records = []
    stats = {"total_images": 0, "total_size_mb": 0, "total_db_rows": 0}

    if conn:
        try:
            # Fetch all records for current user
            cursor = conn.execute(
                "SELECT id, filename, predictions, upload_timestamp FROM upload_history WHERE user_id = ? ORDER BY upload_timestamp DESC",
                (current_user.id,),
            )
            rows = cursor.fetchall()
            stats["total_db_rows"] = len(rows)
            total_bytes = 0

            for row in rows:
                record = dict(row, filename=display_name(row))
                try:
                    preds = json.loads(record["predictions"])
                    record["predictions_json"] = preds
                except (json.JSONDecodeError, TypeError):
                    preds = {}
                    record["predictions_json"] = {}

                # Determine source type
                is_generated = "generation" in preds.get("source", "")
                record["source_type"] = "Generated" if is_generated else "Analyzed"

                # Calculate file size
                filepath = local_path(
                    "generated" if is_generated else "uploads", record["filename"]
                )
                file_size = filepath.stat().st_size if filepath else 0
                record["file_size"] = file_size
                record["file_size_kb"] = round(file_size / 1024, 1) if file_size > 0 else 0
                total_bytes += file_size

                # Parse timestamp
                ts_str = record.get("upload_timestamp")
                if isinstance(ts_str, str) and ts_str:
                    try:
                        record["upload_timestamp"] = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                    except ValueError:
                        pass

                record["image_url"] = history_image_url(record["filename"], is_generated)

                records.append(record)

            stats["total_images"] = len(records)
            stats["total_size_mb"] = round(total_bytes / (1024 * 1024), 2)

        except Exception as e:
            print(f"[ERROR] Storage page: {e}")
        finally:
            conn.close()

    return render_template("storage.html", records=records, stats=stats)


@app.route("/api/storage/stats")
@login_required
def storage_stats_api():
    """Return live storage stats for the current user."""
    conn = get_db_connection()
    if not conn:
        return jsonify({"error": "DB connection failed"}), 500

    try:
        rows = conn.execute(
            "SELECT filename, predictions FROM upload_history WHERE user_id = ?", (current_user.id,)
        ).fetchall()

        total_bytes = 0
        for row in rows:
            filename = row["filename"]
            try:
                preds = json.loads(row["predictions"])
                is_gen = "generation" in preds.get("source", "")
            except:
                is_gen = False
            path = local_path("generated" if is_gen else "uploads", filename)
            if path:
                total_bytes += path.stat().st_size

        return jsonify(
            {
                "total_images": len(rows),
                "total_size_mb": round(total_bytes / (1024 * 1024), 2),
                "total_db_rows": len(rows),
            }
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()
