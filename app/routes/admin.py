from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import app, db
from app.history_db import get_db_connection, is_generated
from app.models import User
from app.services.media import display_name, media_roots
from app.services.storage import delete_account_media


@app.route("/admin")
@login_required
def admin_panel():
    # Secure this route to only admins
    if not current_user.is_admin:
        flash("You do not have permission to access this page.", "danger")
        return redirect(url_for("dashboard"))

    # Fetch all users for the admin to see
    all_users = User.query.order_by(User.created_at.desc()).all()

    # Fetch stats from the active history database.
    conn = get_db_connection()
    total_analyses = 0
    recent_activity = []

    if conn:
        try:
            total_analyses = conn.execute(
                "SELECT COUNT(id) AS total FROM upload_history"
            ).fetchone()["total"]

            # Fetch last 5 analyses for activity feed
            recent_rows = conn.execute("""
                SELECT id,filename, user_id, predictions, upload_timestamp AS uploaded_at
                FROM upload_history
                ORDER BY uploaded_at DESC
                LIMIT 5
            """).fetchall()

            for row in recent_rows:
                user = db.session.get(User, row["user_id"])
                recent_activity.append(
                    {
                        "filename": display_name(row)
                        if row["user_id"] == current_user.id
                        else None,
                        "generated": is_generated(row["predictions"]),
                        "username": user.username if user else "Unknown",
                        "uploaded_at": row["uploaded_at"],
                    }
                )
        except Exception as e:
            print(f"Admin panel couldn't get stats: {e}")
        finally:
            conn.close()

    # Calculate storage usage (uploads folder)
    storage_mb = 0
    try:
        total_size = sum(
            path.stat().st_size
            for folder in media_roots("uploads")
            if folder.is_dir()
            for path in folder.iterdir()
            if path.is_file() and not path.is_symlink()
        )
        storage_mb = round(total_size / (1024 * 1024), 2)
    except Exception as e:
        print(f"Admin panel couldn't calculate storage: {e}")

    return render_template(
        "admin.html",
        all_users=all_users,
        total_analyses=total_analyses,
        storage_mb=storage_mb,
        recent_activity=recent_activity,
    )


@app.route("/admin/toggle_admin/<int:user_id>", methods=["POST"])
@login_required
def toggle_admin(user_id):
    """Promotes a user to admin or demotes an admin to user."""
    if not current_user.is_admin:
        flash("You do not have permission to do this.", "danger")
        return redirect(url_for("dashboard"))

    if user_id == current_user.id:
        flash("You cannot change your own admin status.", "danger")
        return redirect(url_for("admin_panel"))

    user_to_toggle = db.get_or_404(User, user_id)
    user_to_toggle.is_admin = not user_to_toggle.is_admin
    db.session.commit()

    action = "promoted" if user_to_toggle.is_admin else "demoted"
    flash(f"User {user_to_toggle.username} has been {action}.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/delete_user/<int:user_id>", methods=["POST"])
@login_required
def delete_user(user_id):
    """Deletes a user from the database."""
    if not current_user.is_admin:
        flash("You do not have permission to do this.", "danger")
        return redirect(url_for("dashboard"))

    if user_id == current_user.id:
        flash("You cannot delete your own account from the admin panel.", "danger")
        return redirect(url_for("admin_panel"))

    user_to_delete = db.get_or_404(User, user_id)
    try:
        delete_account_media(user_id)
    except OSError:
        flash("Media cleanup incomplete. Account retained. Retry deletion.", "danger")
        return redirect(url_for("admin_panel"))
    db.session.delete(user_to_delete)
    db.session.commit()

    flash(f"User {user_to_delete.username} has been permanently deleted.", "success")
    return redirect(url_for("admin_panel"))


def _selected_users():
    """Accept integer IDs from the dashboard and exclude the acting administrator."""
    data = request.get_json(silent=True)
    ids = data.get("user_ids") if isinstance(data, dict) else None
    if not isinstance(ids, list) or not ids:
        return []
    if any(type(uid) is not int or not 0 < uid <= 2147483647 for uid in ids):
        return []
    return User.query.filter(User.id.in_(set(ids)), User.id != current_user.id).all()


@app.route("/admin/bulk_toggle_admin", methods=["POST"])
@login_required
def bulk_toggle_admin():
    """Toggle admin status for multiple users."""
    if not current_user.is_admin:
        return jsonify({"success": False, "error": "Unauthorized"}), 403

    users = _selected_users()
    if not users:
        return jsonify({"success": False, "error": "No users selected"}), 400

    for user in users:
        user.is_admin = not user.is_admin
    db.session.commit()
    return jsonify({"success": True, "toggled": len(users)})


@app.route("/admin/bulk_delete", methods=["POST"])
@login_required
def bulk_delete():
    """Delete multiple users."""
    if not current_user.is_admin:
        return jsonify({"success": False, "error": "Unauthorized"}), 403

    users = _selected_users()
    if not users:
        return jsonify({"success": False, "error": "No users selected"}), 400

    try:
        for user in users:
            delete_account_media(user.id)
            db.session.delete(user)
    except OSError:
        db.session.rollback()
        return jsonify(success=False, error="Media cleanup incomplete. Retry deletion."), 503
    db.session.commit()
    return jsonify({"success": True, "deleted": len(users)})
