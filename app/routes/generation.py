import hashlib
import json
import uuid
from contextlib import closing
from pathlib import Path

from flask import jsonify, request, session
from flask_login import current_user, login_required
from PIL import Image

from app import app
from app.history_db import get_db_connection
from app.images import valid_upload
from app.services import cloudinary_helper, gemini_processor, groq_processor
from app.services.ai_provider import generate_prompt_from_image, get_ai_text_prompt
from app.services.media import save_cloud_link
from app.services.stability_processor import (
    IMAGE_PROVIDERS,
    GenerationError,
    generate_image_from_prompt,
)

STYLE_PRESETS = {
    "cinematic": ", cinematic lighting, shallow depth of field, dramatic atmosphere, wide angle",
    "anime": ", anime style, vibrant colors, detailed line art, cel shaded",
    "photorealistic": ", raw photo, highly detailed, ultra-realistic, professional photography, sharp focus, f/1.8",
    "digital-art": ", digital art, concept art, highly detailed, smooth, vibrant, illustration",
    "oil-painting": ", oil painting, textured canvas, heavy brush strokes, classical art style, impressionist",
    "cyberpunk": ", cyberpunk, neon lights, futuristic, sci-fi, dark atmosphere, highly detailed, synthwave",
    "low-poly": ", low poly, isometric, blender render, 3d, minimalistic, flat shading, pastel colors",
    "pixel-art": ", pixel art, 16-bit, retro game style, dithering, limited palette",
}


FORMATS = {"square": (1024, 1024), "portrait": (768, 1024), "landscape": (1024, 768)}


def _tags(prompt, style, reference, image_path):
    # Fast local keywords by default. Extra image analysis requires an explicit choice.
    tags = []
    if request.form.get("ai_tags") == "on":
        try:
            if groq_processor.is_available():
                tags = groq_processor.generate_image_tags(str(image_path), num_tags=8)
            if not tags:
                tags = gemini_processor.generate_image_tags(str(image_path), num_tags=8)
        except Exception:
            app.logger.warning("Tagging unavailable, using prompt keywords")
    if not tags:
        tags = [w for w in prompt.lower().split() if len(w) > 3 and w.isalpha()][:5]
    result = {tag.strip().lower() for tag in tags if isinstance(tag, str) and tag.strip()}
    result.add("ai generated")
    if reference:
        result.add("image to image")
    if style != "none":
        result.add(style.replace("-", " "))
    return result


def _reference_prompt(path, style):
    # Keep only one recent description and never reuse it for another photo with the same name.
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for chunk in iter(lambda: source.read(65536), b""):
            digest.update(chunk)
    identity = f"{current_user.id}:{style}:{digest.hexdigest()}"
    last = session.get("last_reference", {})
    if last.get("id") == identity and request.form.get("regenerate") == "true":
        return last["prompt"]
    prompt = generate_prompt_from_image(str(path), prompt_type="recreate", target_style=style)
    if not prompt or prompt.startswith("Error"):
        raise GenerationError("Could not describe this photo. Try another photo or use text.", 503)
    if len(prompt.encode()) <= 1300:
        session["last_reference"] = {"id": identity, "prompt": prompt}
    return prompt.strip()


def _record(
    filename, prompt, full_prompt, style, custom_name, provider, shape, reference_url, fallback
):
    path = Path(app.config["GENERATED_FOLDER"]) / filename
    with Image.open(path) as img:
        metadata = dict(
            format=img.format,
            mode=img.mode,
            width=img.width,
            height=img.height,
            size_bytes=path.stat().st_size,
        )
    caption = custom_name or ("Photo variation" if reference_url else "Generated image")
    predictions = {
        "source": "generation-img2img" if reference_url else "generation-txt2img",
        "prompt": prompt,
        "style_used": style,
        "full_prompt": full_prompt,
        "custom_name": custom_name,
        "model_provider": provider,
        "fallback_used": fallback,
        "aspect": shape,
        "gemini": {"caption": caption},
        "metadata": metadata,
    }
    if reference_url:
        predictions["init_image_url"] = reference_url
    tags = _tags(prompt, style, reference_url, path)
    cloud_url = cloudinary_helper.upload_image(str(path), folder="generated")
    with closing(get_db_connection()) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO upload_history (user_id, filename, predictions) VALUES (?, ?, ?)",
            (current_user.id, filename, json.dumps(predictions)),
        )
        image_id = cursor.lastrowid
        save_cloud_link(cursor, image_id, cloud_url)
        rows = [(image_id, t, "AI-Generated", 0.9) for t in tags]
        if custom_name:
            rows.append((image_id, custom_name.lower(), "Custom", 1.0))
        conn.executemany(
            "INSERT INTO image_tags (image_id,tag_name,source,confidence) VALUES (?,?,?,?)", rows
        )
    return {
        "history_id": image_id,
        "metadata": metadata,
        "model_provider": provider,
        "fallback_used": fallback,
    }


def _generate(reference=None):
    prompt = request.form.get("prompt", "").strip()
    style = request.form.get("style", "none")
    shape = request.form.get("aspect", "square")
    provider = request.form.get("model_provider", "auto")
    custom_name = request.form.get("custom_name", "").strip()
    if reference is None and not 1 <= len(prompt) <= 1200:
        return jsonify(error="Enter a prompt of up to 1,200 characters."), 400
    if provider not in IMAGE_PROVIDERS:
        return jsonify(error="Choose a supported model."), 400
    if (
        shape not in FORMATS
        or (style != "none" and style not in STYLE_PRESETS)
        or len(custom_name) > 100
    ):
        return jsonify(error="Check the size, style and image name."), 400
    width, height = FORMATS[shape]
    ref_path = None
    ref_url = None
    saved = False
    try:
        if reference is not None:
            extension = Path(reference.filename).suffix.lower()
            ref_path = (
                Path(app.config["UPLOAD_FOLDER"]) / f"img2img_src_{uuid.uuid4().hex}{extension}"
            )
            reference.save(ref_path)
            ref_url = f"/uploads/{ref_path.name}"
            prompt = _reference_prompt(ref_path, style)
        full_prompt = prompt + STYLE_PRESETS.get(style, "")
        filename, used_provider = generate_image_from_prompt(
            full_prompt,
            app.config["GENERATED_FOLDER"],
            params={"width": width, "height": height},
            style=style,
            model_provider=provider,
        )
        info = _record(
            filename,
            prompt,
            full_prompt,
            style,
            custom_name,
            used_provider,
            shape,
            ref_url,
            fallback=provider == "auto" and used_provider == "pollinations_flux",
        )
        saved = True
        url = f"/generated/{filename}"
        if ref_url:
            return jsonify(**info, original_image_url=ref_url, generated_image_url=url)
        return jsonify(**info, image_url=url)
    except GenerationError as exc:
        return jsonify(error=str(exc)), exc.status
    except Exception as exc:
        app.logger.error("Image generation failed (%s)", type(exc).__name__)
        return jsonify(
            error="Could not finish and save the image. Check history before retrying."
        ), 500
    finally:
        if ref_path and not saved:
            ref_path.unlink(missing_ok=True)


@app.post("/generate-image")
@login_required
def generate_image_api():
    return _generate()


@app.post("/generate-image-from-image")
@login_required
def generate_image_from_image_api():
    file = request.files.get("init_image")
    if not file or not valid_upload(file):
        return jsonify(error="Choose a valid JPEG, PNG, WebP or GIF image."), 400
    return _generate(file)


@app.post("/generate-prompt-idea")
@login_required
def generate_prompt_idea():
    data = request.get_json(silent=True)
    idea = data.get("idea") if isinstance(data, dict) else None
    if not isinstance(idea, str) or not 1 <= len(idea.strip()) <= 1200:
        return jsonify(error="Enter a short idea first."), 400
    try:
        prompt = get_ai_text_prompt(
            "Rewrite this idea as one concise natural-language prompt for an image generator. "
            "Preserve the subject, requested style and any exact quoted text. Add composition, "
            "lighting and color details. Avoid weights and generic quality tags. "
            "Return only the prompt in under 100 words. Idea: " + idea.strip()
        )
        if prompt and prompt.strip() and not prompt.startswith("Error:"):
            return jsonify(prompt=prompt.strip()[:1200])
    except Exception:
        app.logger.warning("Prompt helper unavailable")
    return jsonify(error="Could not improve your prompt. You can still use the original."), 503
