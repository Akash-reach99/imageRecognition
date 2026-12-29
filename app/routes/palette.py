import re

from flask import jsonify, request
from flask_login import login_required

from app import app
from app.images import get_color_palette, valid_upload
from app.services.ai_provider import get_ai_text_prompt


@app.route("/palette", methods=["POST"])
@login_required
def generate_palette():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if not valid_upload(file):
        return jsonify(error="Choose a valid JPEG, PNG, WebP or GIF image."), 400
    # The browser already has the preview. Only return colors from this request.
    colors = get_color_palette(file.stream)
    if not colors:
        return jsonify(error="Could not extract colors from this image."), 422
    return jsonify(palette=colors)


@app.route("/get-color-name", methods=["POST"])
@login_required
def get_color_name_api():
    data = request.get_json()
    hex_code = data.get("hex_code")

    if not hex_code or not re.match(r"^#(?:[0-9a-fA-F]{3}){1,2}$", hex_code):
        return jsonify({"error": "Invalid hex code provided."}), 400

    try:
        prompt = (
            f"What is the most common, simple name for the color with this "
            f"hex code: {hex_code}? Respond with *only* the color name and nothing else. "
            f"For example, if the code is #FF0000, just respond 'Red'."
        )

        color_name = get_ai_text_prompt(prompt)
        if color_name.startswith("Error:"):
            return jsonify(error=color_name), 503
        color_name = color_name.strip().replace("*", "").replace('"', "")

        return jsonify({"color_name": color_name})

    except Exception as e:
        print(f"[ERROR] Gemini color name generation failed: {e}")
        return jsonify({"error": "Failed to get color name from AI."}), 500
