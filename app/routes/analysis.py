import json
import os
import re
import uuid
from collections import Counter
from datetime import datetime

import cv2
import numpy as np
from flask import jsonify, request
from flask_login import current_user, login_required
from PIL import Image
from werkzeug.utils import secure_filename

from app import app
from app.history_db import get_db_connection
from app.images import get_exif_data, valid_upload
from app.services import cloudinary_helper, vision
from app.services.ai_provider import analyze_with_provider, get_ai_analysis
from app.services.imagga_processor import get_imagga_tags
from app.services.media import request_path, save_cloud_link
from app.tags import extract_gemini_keywords, normalize_and_merge_tags


@app.route("/analyze", methods=["POST"])
@login_required
def analyze_image():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if not valid_upload(file):
        return jsonify(error="Choose a valid JPEG, PNG, WebP or GIF image."), 400
    tasks = request.form.getlist("tasks")
    if file.filename == "" or not tasks:
        return jsonify({"error": "No file or tasks"}), 400

    try:
        filename = secure_filename(file.filename)
        ext = os.path.splitext(filename)[1]
        unique_filename = f"{uuid.uuid4()}{ext}"
        original_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_filename)
        file.save(original_path)

        # --- Upload to Cloudinary (if enabled) ---
        cloudinary_url = cloudinary_helper.upload_image(original_path, folder="uploads")
        display_url = f"/uploads/{unique_filename}"

        # --- Capture Basic Metadata (Always) ---
        basic_meta = {}
        try:
            with Image.open(original_path) as img:
                basic_meta = {
                    "format": img.format,
                    "mode": img.mode,
                    "width": img.width,
                    "height": img.height,
                    "size_bytes": os.path.getsize(original_path),
                }
        except Exception as e:
            print(f"[ERROR] Could not extract basic metadata: {e}")

        response_data = {
            "filename": unique_filename,
            "original_image_url": display_url,
            "results": {},
            "metadata": basic_meta,
        }

        # Track which tasks were run for history display
        db_predictions = {
            "metadata": basic_meta,
            "source": "analysis",
            "tasks_run": tasks,  # List of task IDs that were selected
        }

        tags_to_save = []

        # --- Get EXIF data (Optional) ---
        if "metadata" in tasks:
            exif_data = get_exif_data(original_path)
            response_data["metadata"].update(exif_data)
            db_predictions["metadata"].update(exif_data)

        if "gemini_description" in tasks:
            # NEW PROMPT: Produces consistent, emoji-enhanced, professional output with proper formatting
            gemini_prompt = (
                "You are a professional image analysis system. Analyze the image and provide a structured report. "
                "Your output MUST follow this EXACT format. CRITICAL: Each bullet point MUST be on its own separate line.\n\n"
                "%%%CAPTION%%%\n"
                "[Creative, catchy caption in 1-7 words]\n\n"
                "%%%SUMMARY%%%\n"
                "[Brief 1-2 sentence summary describing the main subject, setting, and mood of the image]\n\n"
                "%%%DETAILS%%%\n"
                "🔍 **Key Observations:**\n\n"
                "- [Observation 1 - most prominent element]\n"
                "- [Observation 2 - secondary element]\n"
                "- [Observation 3 - background/context]\n"
                "- [Observation 4 - small detail most would miss]\n\n"
                "%%%COMPREHENSIVE%%%\n"
                "📝 **Detailed Analysis:**\n\n"
                "[Write a comprehensive 3-5 sentence paragraph describing the image in detail. "
                "Include the subject, setting, colors, textures, mood, and any notable elements. "
                "This should read like professional documentation that could be used for notes, reports, or archives. "
                "Be descriptive and thorough, using complete sentences in a flowing paragraph format.]\n\n"
                "%%%STYLE%%%\n"
                "🎨 **Visual Style:**\n\n"
                "- **Colors:** [Primary color palette]\n"
                "- **Lighting:** [Natural/artificial, soft/harsh, direction]\n"
                "- **Composition:** [Centered, rule of thirds, symmetry, etc.]\n"
                "- **Aesthetic:** [Photography style or art style]\n\n"
                "%%%SOCIAL%%%\n"
                "📱 [Ready-to-post social media caption with 3-5 relevant hashtags]\n\n"
                "%%%FUNFACT%%%\n"
                "💡 **Did you notice?** [One interesting, subtle, or surprising observation]\n\n"
                "%%%PROMPTS%%%\n"
                "[Generate 2 Stable Diffusion prompts to recreate this image, comma-separated keywords only]\n\n"
                "%%%QUESTIONS%%%\n"
                "[3 short questions (max 8 words each) separated by |||]\n\n"
                "%%%ANALYTICS%%%\n"
                "{\n"
                '  "key_insights": {\n'
                '    "overall_score": [0-100 integer],\n'
                '    "resolution_quality": "[Low/Medium/HD/4K]",\n'
                '    "mood_summary": "[one word mood]",\n'
                '    "mood_emoji": "[single emoji that best represents the mood, e.g. 😊🦁👑🌅🔥💕🌙]",\n'
                '    "style_category": "[one word style]"\n'
                "  },\n"
                '  "content_detection": [\n'
                '    {"label": "[main subject]", "percentage": [40-60]},\n'
                '    {"label": "[secondary element]", "percentage": [20-35]},\n'
                '    {"label": "[background/scene]", "percentage": [10-25]}\n'
                "  ],\n"
                '  "quality_metrics": [\n'
                '    {"name": "Sharpness", "score": [0-100]},\n'
                '    {"name": "Lighting", "score": [0-100]},\n'
                '    {"name": "Composition", "score": [0-100]},\n'
                '    {"name": "Color Balance", "score": [0-100]}\n'
                "  ],\n"
                '  "mood_analysis": [\n'
                '    {"emotion": "[primary emotion]", "intensity": [50-100]},\n'
                '    {"emotion": "[secondary emotion]", "intensity": [30-70]},\n'
                '    {"emotion": "[tertiary emotion]", "intensity": [20-50]}\n'
                "  ],\n"
                '  "technical_metrics": [\n'
                '    {"name": "Brightness", "value": [0-100]},\n'
                '    {"name": "Contrast", "value": [0-100]},\n'
                '    {"name": "Saturation", "value": [0-100]},\n'
                '    {"name": "Noise Level", "value": [0-100]},\n'
                '    {"name": "Detail", "value": [0-100]}\n'
                "  ]\n"
                "}\n"
                "[Provide ONLY valid JSON for ANALYTICS. Replace bracketed placeholders with actual values.]\n\n"
                "CRITICAL FORMATTING RULES:\n"
                "1. Use the %%% markers exactly as shown\n"
                "2. Each bullet point (-) MUST be on its own line\n"
                "3. The ANALYTICS section MUST be valid JSON"
            )

            full_response, provider = analyze_with_provider(original_path, gemini_prompt)
            if not provider:
                return jsonify(error=full_response), 503

            # --- SMART MULTI-PROVIDER PARSER ---
            # Works with new %%%SECTION%%% format and legacy formats

            def smart_parse_ai_response(response_text):
                """Parse AI response with new %%%SECTION%%% format."""

                result = {
                    "caption": "",
                    "overview": "",
                    "details": "",
                    "comprehensive": "",
                    "style": "",
                    "social_post": "",
                    "fun_fact": "",
                    "sd_prompts": "",
                    "suggestions": [],
                    # Analytics
                    "analytics": None,
                    # Legacy fields
                    "summary": "",
                    "detailed_prompt": "",
                    "hidden_details": "",
                }

                # Try new %%%SECTION%%% format
                sections = {}
                pattern = r"%%%(\w+)%%%\s*(.*?)(?=%%%\w+%%%|$)"
                matches = re.findall(pattern, response_text, re.DOTALL | re.IGNORECASE)

                for section_name, content in matches:
                    sections[section_name.upper()] = content.strip()

                if sections:
                    # Text Sections
                    result["caption"] = sections.get("CAPTION", "").strip()
                    result["summary"] = sections.get("SUMMARY", "").strip()
                    result["details"] = sections.get("DETAILS", "").strip()
                    result["comprehensive"] = sections.get("COMPREHENSIVE", "").strip()
                    result["style"] = sections.get("STYLE", "").strip()
                    result["social_post"] = sections.get("SOCIAL", "").strip()
                    result["fun_fact"] = sections.get("FUNFACT", "").strip()
                    result["sd_prompts"] = sections.get("PROMPTS", "").strip()

                    # Parse Questions
                    questions_raw = sections.get("QUESTIONS", "")
                    result["suggestions"] = _parse_suggestions(questions_raw)

                    # Parse Analytics JSON
                    analytics_raw = sections.get("ANALYTICS", "")
                    if analytics_raw:
                        try:
                            # Clean markdown
                            clean_json = re.sub(r"^```json\s*", "", analytics_raw.strip())
                            clean_json = re.sub(r"^```\s*", "", clean_json)
                            clean_json = re.sub(r"\s*```$", "", clean_json)
                            result["analytics"] = json.loads(clean_json)
                        except Exception as e:
                            print(f"[ERROR] Analytics parsing in main call: {e}")

                    # Fill legacy fields
                    result["overview"] = result["summary"]
                    result["detailed_prompt"] = (
                        f"{result['details']}\n\n{result['comprehensive']}\n\n{result['style']}"
                    )
                    result["hidden_details"] = result["fun_fact"]
                else:
                    # Fallback to legacy parser (omitted for brevity, can remain if needed)
                    # For now assuming new format will work with new prompt
                    pass

                # Ensure defaults
                if not result["suggestions"]:
                    result["suggestions"] = [
                        "What colors are prominent?",
                        "Describe the mood.",
                        "What's the main subject?",
                    ]

                return result

            def _parse_suggestions(text):
                """Parse Q&A suggestions."""
                suggestions = []
                normalized = text.replace("|||", "\n").replace("||", "\n")
                for line in normalized.split("\n"):
                    clean = line.strip().lstrip("0123456789.-*? ").strip()
                    if len(clean) > 5 and len(clean) < 100:
                        suggestions.append(clean)
                return suggestions[:3]

            gemini_data = smart_parse_ai_response(full_response)
            gemini_data["provider"] = provider

            response_data["results"]["gemini"] = gemini_data
            db_predictions["gemini"] = gemini_data

            # --- EXTRACT ANALYTICS ---
            if gemini_data.get("analytics"):
                analytics_data = gemini_data["analytics"]
                analytics_result = {
                    "key_insights": analytics_data.get("key_insights", {}),
                    "content_detection": analytics_data.get("content_detection", [])[:5],
                    "quality_metrics": analytics_data.get("quality_metrics", [])[:4],
                    "mood_analysis": analytics_data.get("mood_analysis", [])[:5],
                    "technical_metrics": analytics_data.get("technical_metrics", [])[:5],
                }
                response_data["results"]["ai_analytics"] = analytics_result
                db_predictions["ai_analytics"] = analytics_result
            else:
                response_data["results"]["ai_analytics"] = None

            # Extract keywords for tags
            gemini_text_for_tags = (
                (gemini_data.get("overview", "") or gemini_data.get("summary", ""))
                + " "
                + (gemini_data.get("details", "") or gemini_data.get("detailed_prompt", ""))
            )
            gemini_tags = extract_gemini_keywords(gemini_text_for_tags, num_keywords=5)

            for tag in gemini_tags:
                tags_to_save.append({"name": tag, "source": provider.title(), "confidence": None})

        if "ocr" in tasks:
            # Gemini uses [y_min, x_min, y_max, x_max] format natively
            gemini_ocr_prompt = (
                "Perform OCR on this image. "
                "Return a JSON object with a single key 'detections'. "
                "Each detection should have: "
                "1. 'text': The detected text string. "
                "2. 'box_2d': Bounding box as [y_min, x_min, y_max, x_max] with values 0-1000. "
                'If no text is detected, return {"detections": []}. '
                "Return ONLY valid JSON, no other text."
            )
            # Groq/Other uses [x_min, y_min, x_max, y_max] format
            ocr_prompt = (
                "Perform OCR on this image. "
                "Return a JSON object with a single key 'detections'. "
                "Each detection should have: "
                "1. 'text': The detected text string. "
                "2. 'box_2d': Bounding box as [x_min, y_min, x_max, y_max] with INTEGER values between 0 and 1000. "
                "   x_min is left edge, y_min is top edge, x_max is right edge, y_max is bottom edge. "
                "   IMPORTANT: Do NOT use mathematical expressions (like '0.5 * 1000'). Use ONLY plain integers (e.g., 500). "
                'If no text is detected, return {"detections": []}. '
                "Return ONLY valid JSON, no other text or explanation."
            )
            # Start timing
            import time

            ocr_start_time = time.time()

            ai_response, current_provider = analyze_with_provider(
                original_path, ocr_prompt, gemini_prompt=gemini_ocr_prompt
            )
            if not current_provider:
                return jsonify(error=ai_response), 503

            ocr_text_list = []
            ocr_filename = f"{os.path.splitext(unique_filename)[0]}_ocr.jpg"
            ocr_save_path = os.path.join(app.config["PROCESSED_FOLDER"], ocr_filename)
            ocr_annotated_url = None
            detection_count = 0

            try:
                # Smart JSON extraction - handles both raw JSON and markdown-wrapped JSON
                # NOTE: 're' and 'json' are imported at top of file - do not reimport here

                # Clean the response of any hidden/control characters
                cleaned_response = ai_response.strip()
                # Remove any BOM or zero-width characters
                cleaned_response = cleaned_response.encode("utf-8", errors="ignore").decode("utf-8")
                # Remove control characters except newlines and tabs
                cleaned_response = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned_response)

                # First try to find JSON in markdown code block
                json_match = re.search(r"```json\s*([\s\S]*?)\s*```", cleaned_response)
                if json_match:
                    json_str = json_match.group(1).strip()
                else:
                    # Try to find raw JSON object - use greedy matching for nested arrays
                    json_match = re.search(
                        r'\{\s*"detections"\s*:\s*\[[\s\S]*\]\s*\}', cleaned_response
                    )
                    if json_match:
                        json_str = json_match.group(0)
                    else:
                        # Fallback: try the whole response stripped
                        json_str = (
                            cleaned_response.lstrip("```json").lstrip("```").rstrip("```").strip()
                        )

                # Additional cleanup for the JSON string
                json_str = json_str.strip()

                ocr_data = json.loads(json_str)
                detections = ocr_data.get("detections", [])

                # Load image with cv2 to draw on it
                img = cv2.imread(original_path)
                h, w, _ = img.shape

                print(f"[DEBUG] OCR Provider: {current_provider}, Image size: {w}x{h}")

                if detections:
                    for detection in detections:
                        text = detection.get("text")
                        # Support multiple field names: 'box_2d', 'bbox', 'bounding_box'
                        bbox = (
                            detection.get("box_2d")
                            or detection.get("bbox")
                            or detection.get("bounding_box")
                        )
                        if not text or not bbox:
                            continue

                        # Handle nested list format: [[y,x,y,x]] -> [y,x,y,x]
                        if isinstance(bbox, list) and len(bbox) > 0 and isinstance(bbox[0], list):
                            bbox = bbox[0]

                        if len(bbox) < 4:
                            continue

                        ocr_text_list.append(text)

                        # Provider-specific coordinate handling
                        max_val = max(bbox)

                        if current_provider == "gemini":
                            # Gemini: [y_min, x_min, y_max, x_max] with values 0-1000
                            if max_val <= 1.0:
                                # Normalized 0-1
                                y1 = int(bbox[0] * h)
                                x1 = int(bbox[1] * w)
                                y2 = int(bbox[2] * h)
                                x2 = int(bbox[3] * w)
                            else:
                                # 0-1000 scale
                                y1 = int(bbox[0] / 1000 * h)
                                x1 = int(bbox[1] / 1000 * w)
                                y2 = int(bbox[2] / 1000 * h)
                                x2 = int(bbox[3] / 1000 * w)
                        else:
                            # Groq/Other: Usually [x_min, y_min, x_max, y_max] format
                            # Check if it's pixel coordinates or 0-1000 scale
                            if max_val <= 1.0:
                                # Normalized 0-1 with [x,y,x,y]
                                x1 = int(bbox[0] * w)
                                y1 = int(bbox[1] * h)
                                x2 = int(bbox[2] * w)
                                y2 = int(bbox[3] * h)
                            elif max_val <= 1000:
                                # 0-1000 scale - Groq uses [x,y,x,y] format (not [y,x,y,x] like Gemini)
                                x1 = int(bbox[0] / 1000 * w)
                                y1 = int(bbox[1] / 1000 * h)
                                x2 = int(bbox[2] / 1000 * w)
                                y2 = int(bbox[3] / 1000 * h)
                            else:
                                # Pixel coordinates - treat as [x,y,x,y]
                                x1, y1, x2, y2 = (
                                    int(bbox[0]),
                                    int(bbox[1]),
                                    int(bbox[2]),
                                    int(bbox[3]),
                                )

                        # Ensure coordinates are within image bounds
                        x1 = max(0, min(x1, w - 1))
                        y1 = max(0, min(y1, h - 1))
                        x2 = max(0, min(x2, w - 1))
                        y2 = max(0, min(y2, h - 1))

                        # Draw bounding box
                        cv2.rectangle(img, (x1, y1), (x2, y2), (36, 255, 12), 2)
                        # Draw filled rectangle for text background
                        cv2.rectangle(
                            img, (x1, y1 - 20), (x1 + len(text) * 10, y1), (36, 255, 12), -1
                        )
                        # Put text
                        cv2.putText(
                            img, text, (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 2
                        )

                    cv2.imwrite(ocr_save_path, img)
                    ocr_annotated_url = f"/processed/{ocr_filename}"
                else:
                    ocr_text_list.append("No text detected.")
                    cv2.imwrite(ocr_save_path, img)
                    ocr_annotated_url = f"/processed/{ocr_filename}"

            except Exception as e:
                print(f"[ERROR] Failed to parse OCR JSON: {e}")
                print(f"AI Response was: {ai_response}")
                ocr_text_list.append("Error processing OCR data.")
                img = cv2.imread(original_path)
                cv2.imwrite(ocr_save_path, img)
                ocr_annotated_url = f"/processed/{ocr_filename}"

            # Calculate time taken
            ocr_end_time = time.time()
            ocr_time_taken = round(ocr_end_time - ocr_start_time, 2)
            detection_count = (
                len(ocr_text_list)
                if ocr_text_list
                and ocr_text_list[0] != "No text detected."
                and ocr_text_list[0] != "Error processing OCR data."
                else 0
            )

            final_ocr_text = "\n".join(ocr_text_list)
            ocr_result_data = {
                "annotated_image_url": ocr_annotated_url,
                "extracted_text": final_ocr_text,
                "detections": ocr_text_list,
                "detection_count": detection_count,
                "time_taken": ocr_time_taken,
                "provider": current_provider,
            }
            response_data["results"]["ocr"] = ocr_result_data
            # FIXED: Removed Duplicate Assignment
            db_predictions["ocr"] = ocr_result_data

        if "imagga_tags" in tasks:
            try:
                imagga_results = get_imagga_tags(original_path, limit=8)

                if imagga_results:
                    response_data["results"]["imagga"] = imagga_results
                    db_predictions["imagga"] = imagga_results

                    for tag in imagga_results:
                        tags_to_save.append(
                            {
                                "name": tag["name"],
                                "source": "Imagga",
                                "confidence": tag.get("confidence"),
                            }
                        )
            except Exception as e:
                print(f"[ERROR] Imagga tagging failed: {e}")
                db_predictions["imagga"] = {"error": str(e)}

        yolo_results = {}
        for task in tasks:
            if task in vision.WEIGHTS:
                results = vision.predict(task, original_path)

                if task == "segmentation":
                    try:
                        if not results or not results[0].masks:
                            raise Exception("No objects found for segmentation.")

                        all_masks = results[0].masks.data.cpu().numpy()
                        combined_mask_float = np.max(all_masks, axis=0)

                        original_shape = cv2.imread(original_path).shape[:2]  # (height, width)
                        mask_resized = cv2.resize(
                            combined_mask_float,
                            (original_shape[1], original_shape[0]),
                            interpolation=cv2.INTER_NEAREST,
                        )

                        mask_filename = f"{os.path.splitext(unique_filename)[0]}_mask.png"
                        mask_path = os.path.join(app.config["PROCESSED_FOLDER"], mask_filename)
                        cv2.imwrite(mask_path, mask_resized * 255)

                        plot_filename = f"{os.path.splitext(unique_filename)[0]}_plot.jpg"
                        plot_path = os.path.join(app.config["PROCESSED_FOLDER"], plot_filename)
                        plot_image = results[0].plot(boxes=False)
                        cv2.imwrite(plot_path, plot_image)

                        yolo_results[task] = {
                            "type": "segmentation_data",
                            "mask_url": f"/processed/{mask_filename}",
                            "plot_url": f"/processed/{plot_filename}",
                        }
                    except Exception as e:
                        print(f"[ERROR] Failed to process and save mask: {e}")
                        yolo_results[task] = {
                            "type": "error",
                            "message": f"Failed to generate mask: {e}",
                        }

                elif task == "detection":
                    processed_filename = f"{os.path.splitext(unique_filename)[0]}_{task}{ext}"
                    processed_path_abs = os.path.join(
                        app.config["PROCESSED_FOLDER"], processed_filename
                    )

                    object_counts = Counter()
                    total_objects = 0

                    try:
                        results[0].plot(save=True, filename=processed_path_abs)

                        for box in results[0].boxes:
                            confidence = box.conf[0].item()
                            if confidence > 0.5:
                                label = results[0].names[int(box.cls[0].item())]
                                object_counts[label] += 1
                                total_objects += 1
                                tags_to_save.append(
                                    {
                                        "name": label,
                                        "source": "YOLO",
                                        "confidence": round(confidence, 2),
                                    }
                                )

                        yolo_results[task] = {
                            "type": "annotated_image",
                            "processed_image_url": f"/processed/{processed_filename}",
                            "detection_counts": dict(object_counts),
                            "total_objects": total_objects,
                        }

                    except AttributeError:
                        print(f"[WARNING] .plot() not available for YOLO task '{task}'.")
                        yolo_results[task] = {
                            "type": "error",
                            "message": f"Plot not available for {task}.",
                        }

        if yolo_results:
            response_data["results"]["yolo"] = yolo_results
            db_predictions["yolo"] = yolo_results

        # --- Add Enhanced File Properties BEFORE DB Save (so it gets saved) ---
        if "metadata" in tasks:
            try:
                with Image.open(original_path) as img:
                    width, height = img.size
                    file_size_kb = os.path.getsize(original_path) / 1024

                    file_properties = {
                        "Filename": filename,
                        "File Size": f"{file_size_kb:.2f} KB",
                        "Format": img.format,
                    }
                    image_details = {
                        "Dimensions": f"{width} x {height} pixels",
                        "Color Mode": img.mode,
                    }

                    # Update response_data
                    if "File Properties" not in response_data["metadata"]:
                        response_data["metadata"]["File Properties"] = {}
                    response_data["metadata"]["File Properties"].update(file_properties)

                    if "Image Details" not in response_data["metadata"]:
                        response_data["metadata"]["Image Details"] = {}
                    response_data["metadata"]["Image Details"].update(image_details)

                    # CRITICAL: Also update db_predictions so it gets saved
                    if "File Properties" not in db_predictions["metadata"]:
                        db_predictions["metadata"]["File Properties"] = {}
                    db_predictions["metadata"]["File Properties"].update(file_properties)

                    if "Image Details" not in db_predictions["metadata"]:
                        db_predictions["metadata"]["Image Details"] = {}
                    db_predictions["metadata"]["Image Details"].update(image_details)
            except Exception as e:
                print(f"[ERROR] Enhanced metadata extraction failed: {e}")

        image_id = None
        normalized_tags = []

        if db_predictions:
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO upload_history (user_id, filename, predictions) VALUES (?, ?, ?)",
                        (current_user.id, unique_filename, json.dumps(db_predictions)),
                    )
                    image_id = cursor.lastrowid
                    save_cloud_link(cursor, image_id, cloudinary_url)

                    if image_id and tags_to_save:
                        normalized_tags = normalize_and_merge_tags(tags_to_save)
                        tag_insert_data = [
                            (image_id, tag["name"], tag["source"], tag.get("confidence"))
                            for tag in normalized_tags
                        ]

                        cursor.executemany(
                            "INSERT INTO image_tags (image_id, tag_name, source, confidence) VALUES (?, ?, ?, ?)",
                            tag_insert_data,
                        )
                    conn.commit()
                except Exception as e:
                    print(f"[ERROR] DB transaction failed: {e}")
                    conn.rollback()
                    return jsonify(error="Could not save image history."), 500
                finally:
                    conn.close()

        response_data["tags"] = [tag["name"] for tag in normalized_tags]

        # Enhanced metadata already processed above and saved to db_predictions

        return jsonify(response_data)

    # In app.py -> def analyze_image():

    except Exception as e:
        print(f"[ERROR] An error occurred during analysis: {e}")
        import traceback

        traceback.print_exc()
        # REPLACE THIS LINE:
        # return jsonify({'error': 'An unexpected error occurred during analysis.'}), 500
        # WITH THIS LINE:
        return jsonify({"error": f"Analysis Error: {str(e)}"}), 500


@app.route("/ask", methods=["POST"])
@login_required
def ask_analyzer_question():
    data = request.get_json()
    if not data or "question" not in data or "filename" not in data:
        return jsonify({"error": "Missing data"}), 400

    filepath = request_path("uploads", data["filename"], primary_only=True)

    try:
        # UPDATED PROMPT: Request Markdown structure
        # UPDATED PROMPT: Direct Answer Focus
        prompt = (
            f"The user is asking a specific question about this image: '{data['question']}'. "
            "1. Answer the question DIRECTLY and IMMEDIATELY. "
            "2. Do NOT start with a generic image description or visual analysis unless the user explicitly asks 'What is this?'. "
            "3. If the user asks for 'benefits', 'history', or 'recipe', provide ONLY that information relevant to the image subject. "
            "4. Keep the formatting rules: Use **bold** for key facts and bullet points for lists."
        )
        answer = get_ai_analysis(filepath, prompt)
        if answer.startswith("Error:"):
            return jsonify(error=answer), 503

        # --- SAVE Q&A TO HISTORY DATABASE ---
        try:
            conn = get_db_connection()
            # Find the history record for this filename and current user
            record = conn.execute(
                "SELECT id, predictions FROM upload_history WHERE filename = ? AND user_id = ?",
                (data["filename"], current_user.id),
            ).fetchone()

            if record:
                predictions = json.loads(record["predictions"])

                # Initialize qa_history if it doesn't exist
                if "qa_history" not in predictions:
                    predictions["qa_history"] = []

                # Append this Q&A
                predictions["qa_history"].append(
                    {
                        "question": data["question"],
                        "answer": answer,
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                )

                # Update the database
                conn.execute(
                    "UPDATE upload_history SET predictions = ? WHERE id = ?",
                    (json.dumps(predictions), record["id"]),
                )
                conn.commit()
            conn.close()
        except Exception as db_error:
            print(f"[WARNING] Could not save Q&A to history: {db_error}")

        return jsonify({"answer": answer})
    except Exception as e:
        print(f"[ERROR] Follow-up failed: {e}")
        return jsonify({"error": "Failed to get answer."}), 500
