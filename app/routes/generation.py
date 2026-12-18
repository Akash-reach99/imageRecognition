import json
import os
import uuid

from flask import jsonify, request, session
from flask_login import current_user, login_required
from PIL import Image
from werkzeug.utils import secure_filename

from app import app
from app.history_db import get_db_connection
from app.images import valid_upload
from app.services import cloudinary_helper, gemini_processor, groq_processor
from app.services.ai_provider import generate_prompt_from_image, get_ai_text_prompt
from app.services.media import save_cloud_link
from app.services.stability_processor import generate_image_from_prompt

STYLE_PRESETS = {
    "cinematic": ", cinematic lighting, shallow depth of field, 8k, masterpiece, highly detailed, dramatic atmosphere, wide angle",
    "anime": ", anime style, studio ghibli, vibrant colors, detailed line art, cel shaded, trending on artstation",
    "photorealistic": ", 8k, raw photo, highly detailed, ultra-realistic, professional photography, sharp focus, f/1.8",
    "digital-art": ", digital art, concept art, trending on artstation, highly detailed, smooth, vibrant, illustration",
    "oil-painting": ", oil painting, textured canvas, heavy brush strokes, classical art style, impressionist",
    "cyberpunk": ", cyberpunk, neon lights, futuristic, sci-fi, dark atmosphere, highly detailed, synthwave",
    "low-poly": ", low poly, isometric, blender render, 3d, minimalistic, flat shading, pastel colors",
    "pixel-art": ", pixel art, 16-bit, retro game style, dithering, limited palette",
}


@app.route("/generate-image", methods=["POST"])
@login_required
def generate_image_api():
    base_prompt = request.form.get("prompt")
    style = request.form.get("style", "none")  # Get the style from the form
    custom_name = request.form.get("custom_name", "").strip()  # Custom name from user
    model_provider = request.form.get("model_provider", "auto")  # Model provider selection

    if not base_prompt:
        return jsonify({"error": "Prompt is missing."}), 400

    try:
        # 1. Append Style Modifiers
        modifier = STYLE_PRESETS.get(style, "")
        final_prompt = f"{base_prompt}{modifier}"

        # 2. Generate Image with the modified prompt (pass model_provider)
        filename = generate_image_from_prompt(
            final_prompt, app.config["GENERATED_FOLDER"], style=style, model_provider=model_provider
        )

        # --- Upload generated image to Cloudinary (if enabled) ---
        gen_local_path = os.path.join(app.config["GENERATED_FOLDER"], filename)
        cloudinary_gen_url = cloudinary_helper.upload_image(gen_local_path, folder="generated")
        gen_display_url = f"/generated/{filename}"

        # 3. Generate AI Tags for the image using Groq (with Gemini fallback)
        image_path = gen_local_path
        ai_tags = []

        # Try Groq first
        if groq_processor.is_available():
            ai_tags = groq_processor.generate_image_tags(image_path, num_tags=8)

        # Fallback to Gemini if Groq failed or returned empty
        if not ai_tags:
            ai_tags = gemini_processor.generate_image_tags(image_path, num_tags=8)

        # Extract keywords from prompt as backup tags
        if not ai_tags:
            # Simple keyword extraction from prompt
            words = base_prompt.lower().split()
            ai_tags = [w for w in words if len(w) > 3 and w.isalpha()][:5]

        # Add style as a tag
        if style and style != "none":
            ai_tags.append(style.replace("-", " "))

        # Add "ai generated" tag for searchability
        ai_tags.append("ai generated")

        # Extract metadata from generated image
        generated_meta = {}
        try:
            with Image.open(image_path) as img:
                generated_meta = {
                    "format": img.format,
                    "mode": img.mode,
                    "width": img.width,
                    "height": img.height,
                    "size_bytes": os.path.getsize(image_path),
                }
        except Exception as e:
            print(f"[ERROR] Error getting generated image metadata: {e}")

        # 4. Prepare data for History DB
        caption = custom_name if custom_name else f"AI Generated Image ({style} style)"
        predictions_data = {
            "source": "generation-txt2img",
            "prompt": base_prompt,  # Store original prompt (what user typed)
            "style_used": style,  # Store the style key
            "full_prompt": final_prompt,  # Store actual prompt used
            "custom_name": custom_name,  # Store user's custom name
            "gemini": {"caption": caption},
            "metadata": generated_meta,  # Save metadata
        }

        # 5. Save to Database (history + tags)
        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO upload_history (user_id, filename, predictions) VALUES (?, ?, ?)",
                    (current_user.id, filename, json.dumps(predictions_data)),
                )
                image_id = cursor.lastrowid
                save_cloud_link(cursor, image_id, cloudinary_gen_url)

                # Save AI-generated tags
                for tag in ai_tags:
                    tag_clean = tag.strip().lower()
                    if tag_clean:
                        cursor.execute(
                            "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
                            (image_id, tag_clean, "AI-Generated", 0.9),
                        )

                # Save custom name as a tag too (for searchability)
                if custom_name:
                    cursor.execute(
                        "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
                        (image_id, custom_name.lower(), "Custom", 1.0),
                    )

                conn.commit()
                print(
                    f"[INFO] Saved generated image with {len(ai_tags)} tags + custom name: {custom_name}"
                )
            except Exception as e:
                print(f"[ERROR] Failed to save generated image to history: {e}")
                conn.rollback()
                return jsonify(error="Could not save image history."), 500
            finally:
                conn.close()

        return jsonify({"image_url": gen_display_url})

    except Exception as e:
        print(f"[ERROR] Image generation failed: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/generate-prompt-idea", methods=["POST"])
@login_required
def generate_prompt_idea():
    data = request.get_json()
    idea = data.get("idea")
    if not idea:
        return jsonify({"error": "No idea provided"}), 400
    try:
        prompt_template = (
            "Act as a technical prompt generator for Stable Diffusion XL. "
            "Translate the concept '{idea}' into a prompt. "
            "CRITICAL FOR TEXT RENDERING: If the user requests text, names, or words to appear ON or IN the image (e.g., 'with NAME written on it', 'label saying X', 'cup with NAME'), "
            "use NATURAL LANGUAGE format WITHOUT weights. "
            'Format: text "EXACT_TEXT" on SURFACE, [subject description], [context], [style], [lighting], [quality keywords]. '
            "Example for 'coffee cup with Jack written on it': text \"Jack\" on cup side, white coffee mug on wooden table, close-up, photorealistic, warm lighting, highly detailed, sharp focus, 8k, masterpiece. "
            "DO NOT use parentheses or weights like (keyword:1.2) when text is requested - they confuse the AI and appear as literal text in the image. "
            "If NO text is requested, then use weighted syntax: '(Main Subject:1.3), (Action), (Context), (Art Style:1.2), (Lighting), (Camera/View), (Quality tags)'. "
            "Include quality keywords: highly detailed, sharp focus, professional quality, 8k, masterpiece, best quality. "
            "CRITICAL: No filler words like 'A picture of'. Output ONLY the prompt."
        )

        formatted_prompt = prompt_template.format(idea=idea)
        generated_prompt = get_ai_text_prompt(formatted_prompt)
        if generated_prompt.startswith("Error:"):
            raise Exception(generated_prompt)
        return jsonify({"prompt": generated_prompt.strip()})
    # ... inside the try/except block ...
    except Exception as e:
        print(f"[ERROR] Prompt idea generation failed: {e}")
        # REPLACE THIS LINE:
        # return jsonify({'error': 'Failed to generate prompt idea.'}), 500
        # WITH THIS LINE:
        return jsonify({"error": f"Prompt Gen Failed: {str(e)}"}), 500


@app.route("/generate-image-from-image", methods=["POST"])
@login_required
def generate_image_from_image_api():
    # 1. Validation
    if "init_image" not in request.files:
        return jsonify({"error": "No image uploaded"}), 400

    file = request.files["init_image"]
    if not valid_upload(file):
        return jsonify(error="Choose a valid JPEG, PNG, WebP or GIF image."), 400
    style = request.form.get("style", "none")
    custom_name = request.form.get("custom_name", "").strip()  # Custom name from user
    model_provider = request.form.get("model_provider", "auto")  # Model provider selection

    if file.filename == "":
        return jsonify({"error": "No image selected"}), 400

    try:
        # 2. Save uploaded image
        # We save this PERMANENTLY (or at least don't delete immediately)
        # so it can be displayed in the frontend as "Original".
        filename = secure_filename(file.filename)
        # Use a unique name to prevent overwrites, but keep extension
        unique_name = f"img2img_src_{uuid.uuid4()}_{filename}"
        save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
        file.save(save_path)

        # URL for the frontend to display the original
        original_image_url = f"/uploads/{unique_name}"

        # --- PROMPT CACHING LOGIC ---
        # We use the filename as a key to know if we're working on the same image
        # If the user uploads a NEW image, the filename changes, so we regenerate.

        # Check if we have a cached prompt for this specific image and style
        cache_key = f"prompt_cache_{filename}_{style}"
        cached_prompt = session.get(cache_key)

        if cached_prompt and request.form.get("regenerate") == "true":
            # If "regenerate" flag is sent AND we have a cache, use it!
            print(f"[INFO] Using CACHED prompt for {filename} ({style})")
            base_prompt = cached_prompt
        else:
            # 3. Use Gemini to create a Style-Aware Prompt (Fresh Generation)
            print(f"[INFO] Asking AI to describe {filename} in '{style}' style...")

            # Pass the 'style' to Gemini so it avoids conflicting terms (like 'photorealistic' vs 'low-poly')
            base_prompt = generate_prompt_from_image(
                save_path, prompt_type="recreate", target_style=style
            )

            if base_prompt.startswith("Error"):
                raise Exception(f"AI request failed: {base_prompt}")

            # Store in session for next time
            session[cache_key] = base_prompt
            print(f"[INFO] Coded prompt into session: {cache_key}")

        # 4. Append Style Modifiers (Double enforcement)
        # We still add the preset keywords to ensure the generator gets the specific tech specs (e.g., 'unreal engine', '8k')
        modifier = STYLE_PRESETS.get(style, "")
        final_prompt = f"{base_prompt}{modifier}"

        print(f"[INFO] Final Prompt: {final_prompt}")

        # 5. GENERATE (pass model_provider)
        generated_filename = generate_image_from_prompt(
            final_prompt, app.config["GENERATED_FOLDER"], style=style, model_provider=model_provider
        )

        # --- Upload generated image to Cloudinary (if enabled) ---
        gen_local_path = os.path.join(app.config["GENERATED_FOLDER"], generated_filename)
        cloudinary_gen_url = cloudinary_helper.upload_image(gen_local_path, folder="generated")
        gen_display_url = f"/generated/{generated_filename}"

        # 6. Generate AI Tags for the image using Groq (with Gemini fallback)
        image_path = gen_local_path
        ai_tags = []

        # Try Groq first
        if groq_processor.is_available():
            ai_tags = groq_processor.generate_image_tags(image_path, num_tags=8)

        # Fallback to Gemini if Groq failed or returned empty
        if not ai_tags:
            ai_tags = gemini_processor.generate_image_tags(image_path, num_tags=8)

        # Fallback: Extract keywords from prompt
        if not ai_tags:
            words = base_prompt.lower().split()
            ai_tags = [w for w in words if len(w) > 3 and w.isalpha()][:5]

        # Add style and "ai generated" tags
        if style and style != "none":
            ai_tags.append(style.replace("-", " "))
        ai_tags.append("ai generated")
        ai_tags.append("image to image")

        # Extract metadata from generated image
        generated_meta = {}
        try:
            with Image.open(image_path) as img:
                generated_meta = {
                    "format": img.format,
                    "mode": img.mode,
                    "width": img.width,
                    "height": img.height,
                    "size_bytes": os.path.getsize(image_path),
                }
        except Exception as e:
            print(f"[ERROR] Error getting generated img2img metadata: {e}")

        # 7. Save to History DB
        caption = custom_name if custom_name else f"AI Image Recreation ({style} style)"
        predictions_data = {
            "source": "generation-img2img",
            "prompt": base_prompt,
            "style_used": style,
            "full_prompt": final_prompt,
            "custom_name": custom_name,
            "init_image_url": original_image_url,
            "gemini": {"caption": caption},
            "metadata": generated_meta,
        }

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO upload_history (user_id, filename, predictions) VALUES (?, ?, ?)",
                    (current_user.id, generated_filename, json.dumps(predictions_data)),
                )
                image_id = cursor.lastrowid
                save_cloud_link(cursor, image_id, cloudinary_gen_url)

                # Save AI-generated tags
                for tag in ai_tags:
                    tag_clean = tag.strip().lower()
                    if tag_clean:
                        cursor.execute(
                            "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
                            (image_id, tag_clean, "AI-Generated", 0.9),
                        )

                # Save custom name as a tag too (for searchability)
                if custom_name:
                    cursor.execute(
                        "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
                        (image_id, custom_name.lower(), "Custom", 1.0),
                    )

                conn.commit()
                print(f"[INFO] Saved img2img with {len(ai_tags)} tags + custom name: {custom_name}")
            except Exception as e:
                print(f"[ERROR] Failed to save to history: {e}")
                conn.rollback()
                return jsonify(error="Could not save image history."), 500
            finally:
                conn.close()

        # REMOVED: os.remove(save_path)
        # We do NOT delete the file so the user can see "Original vs Generated" in the UI.

        return jsonify(
            {"original_image_url": original_image_url, "generated_image_url": gen_display_url}
        )

    except Exception as e:
        print(f"[ERROR] Recreation failed: {e}")
        return jsonify({"error": str(e)}), 500
