import os
import uuid
from tempfile import TemporaryDirectory

from flask import jsonify, request
from flask_login import login_required
from werkzeug.exceptions import HTTPException, NotFound
from werkzeug.utils import secure_filename

from app import app
from app.images import valid_upload
from app.services import image_editor_processor
from app.services.media import register_standalone, request_path


@app.route("/edit/spotlight", methods=["POST"])
@login_required
def edit_spotlight():
    try:
        data = request.get_json()
        original_path, mask_path = _get_file_paths_from_urls(data)

        # --- NEW: Get intensity from request, default to 50 ---
        intensity = int(data.get("intensity", 50))

        # --- NEW: Pass intensity to the processor ---
        pil_image = image_editor_processor.apply_spotlight_effect(
            original_path, mask_path, intensity
        )

        return jsonify(_save_and_get_url(pil_image))
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] /edit/spotlight failed: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/edit/remove-bg", methods=["POST"])
@login_required
def edit_remove_bg():
    if "file" in request.files:
        file = request.files["file"]
        if not valid_upload(file):
            return jsonify(error="Choose a valid image."), 400
        try:
            with TemporaryDirectory() as temp:
                original = os.path.join(temp, "source" + os.path.splitext(file.filename)[1])
                file.save(original)
                result = image_editor_processor.apply_remove_background(original, None)
                return jsonify(_save_and_get_url(result.convert("RGBA")))
        except Exception:
            app.logger.exception("Background removal failed")
            return jsonify(
                error="Could not remove the background. Check the local model and try again."
            ), 500
    try:
        data = request.get_json()
        original_path, mask_path = _get_file_paths_from_urls(data)

        # Apply the background removal
        pil_image = image_editor_processor.apply_remove_background(original_path, mask_path)

        return jsonify(_save_and_get_url(pil_image))
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] /edit/remove-bg failed: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/edit/blur-bg", methods=["POST"])
@login_required
def edit_blur_bg():
    try:
        data = request.get_json()
        original_path, mask_path = _get_file_paths_from_urls(data)

        # Get blur amount (default 15 if not sent)
        blur_amount = int(data.get("blur_amount", 15))

        pil_image = image_editor_processor.apply_blur_background(
            original_path, mask_path, blur_amount
        )

        return jsonify(_save_and_get_url(pil_image))
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] /edit/blur-bg failed: {e}")
        return jsonify({"error": str(e)}), 500


def _get_file_paths_from_urls(data):
    original = data.get("original_url")
    mask = data.get("mask_url")
    if (
        not isinstance(original, str)
        or not original.startswith(("/uploads/", "/generated/"))
        or not isinstance(mask, str)
        or not mask.startswith("/processed/")
    ):
        raise NotFound()
    _, kind, name = original.split("/", 2)
    mask_path = request_path("processed", mask.removeprefix("/processed/"))
    return request_path(kind, name), mask_path


def _save_and_get_url(pil_image):
    """Helper to save the processed image and return the JSON response."""
    # Determine extension and save path
    ext = ".png" if pil_image.mode == "RGBA" else ".jpg"
    new_filename = f"{uuid.uuid4().hex}{ext}"
    save_path = os.path.join(app.config["PROCESSED_FOLDER"], new_filename)

    # Save image
    if ext == ".jpg":
        pil_image.convert("RGB").save(save_path, "JPEG", quality=95)
    else:
        pil_image.save(save_path, "PNG")

    register_standalone("processed", new_filename)
    return {
        "status": "success",
        "processed_image_url": f"/processed/{new_filename}",
        "filename": new_filename,
    }


@app.route("/edit/smart-crop", methods=["POST"])
@login_required
def edit_smart_crop():
    try:
        data = request.get_json()
        original_path, mask_path = _get_file_paths_from_urls(data)
        pil_image = image_editor_processor.apply_smart_crop(original_path, mask_path)
        return jsonify(_save_and_get_url(pil_image))
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] /edit/smart-crop failed: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/edit/filter", methods=["POST"])
@login_required
def edit_filter():
    # 1. Check if file is present
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if not valid_upload(file):
        return jsonify(error="Choose a valid JPEG, PNG, WebP or GIF image."), 400
    filter_type = request.form.get("filter_name", "bw")  # User snippet uses 'filter_name'

    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400

    try:
        # 2. Save the uploaded file temporarily
        # We need to save it because image_editor_processor expects a path for cv2.imread
        filename = secure_filename(file.filename)
        # Use a temp name to avoid conflicts if needed, or just overwrite/use distinct name
        temp_filename = f"temp_upload_{uuid.uuid4().hex[:8]}_{filename}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], temp_filename)
        file.save(filepath)

        # 3. Apply the filter
        # Ensure image_editor_processor.apply_filter is available (it is)
        pil_image = image_editor_processor.apply_filter(filepath, filter_type)

        response = _save_and_get_url(pil_image)

        # Cleanup temp file
        try:
            os.remove(filepath)
        except:
            pass

        return jsonify(response)

    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] /edit/filter failed: {e}")
        return jsonify({"error": str(e)}), 500
