import json
import os
from io import BytesIO
from xml.sax.saxutils import escape

from flask import flash, redirect, send_file, url_for
from flask_login import current_user, login_required
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app import app
from app.history_db import get_db_connection
from app.services.media import display_name, local_path, request_path


def report_text(value):
    """Only the report template may supply ReportLab markup."""
    return escape(str(value)).replace("\n", "<br/>")


@app.route("/history/download_pdf/<int:record_id>")
@login_required
def download_pdf(record_id):
    conn = get_db_connection()
    # Only allow download if record belongs to current user
    record = conn.execute(
        "SELECT * FROM upload_history WHERE id = ? AND user_id = ?", (record_id, current_user.id)
    ).fetchone()

    if not record:
        conn.close()
        flash("Record not found.", "danger")
        return redirect(url_for("history"))

    # Fetch Tags
    tags_cursor = conn.execute(
        "SELECT tag_name, confidence FROM image_tags WHERE image_id = ?", (record_id,)
    )
    tags = tags_cursor.fetchall()
    conn.close()

    # Parse Data
    filename = display_name(record)
    predictions = json.loads(record["predictions"])
    timestamp = record["upload_timestamp"]

    # Determine Main Image Path (local or Cloudinary)
    is_generated = "generation" in predictions.get("source", "")
    image_path = request_path(
        "generated" if is_generated else "uploads", filename, primary_only=True
    )

    # --- PDF Helper: Add Image ---
    def add_image_to_story(path, max_w, max_h, story_list):
        if os.path.exists(path):
            try:
                img = RLImage(str(path))
                img_width = img.drawWidth
                img_height = img.drawHeight

                if img_width > max_w:
                    scale = max_w / img_width
                    img_width = max_w
                    img_height = img_height * scale

                if img_height > max_h:
                    scale = max_h / img_height
                    img_height = max_h
                    img_width = img_width * scale

                img.drawHeight = img_height
                img.drawWidth = img_width
                story_list.append(img)
            except Exception:
                story_list.append(Paragraph("[Image unavailable]", styles["Normal"]))

    # --- PDF Generation ---
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter, rightMargin=72, leftMargin=72, topMargin=72, bottomMargin=18
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Justify", alignment=TA_JUSTIFY))
    styles.add(ParagraphStyle(name="WrapBold", parent=styles["Normal"], fontSize=10, leading=12))

    story = []

    # 1. Title
    story.append(Paragraph("Analysis Report", styles["Title"]))
    story.append(Paragraph(f"File: {report_text(filename)}", styles["Heading3"]))
    story.append(Paragraph(f"Date: {report_text(timestamp)}", styles["Normal"]))
    story.append(Spacer(1, 12))

    # 2. Main Image
    add_image_to_story(image_path, 6 * inch, 5 * inch, story)
    story.append(Spacer(1, 12))

    # 3. Generated Image Details (Reference Image & Prompts)
    if is_generated:
        story.append(Paragraph("Generation Details", styles["Heading2"]))

        # Display Prompt
        if "prompt" in predictions:
            story.append(
                Paragraph(f"<b>Prompt:</b> {report_text(predictions['prompt'])}", styles["Normal"])
            )
            story.append(Spacer(1, 6))

        if "style_used" in predictions:
            story.append(
                Paragraph(
                    f"<b>Style:</b> {report_text(predictions['style_used'])}", styles["Normal"]
                )
            )
            story.append(Spacer(1, 6))

        # Display Reference Image if available
        if "init_image_url" in predictions:
            ref_url = predictions["init_image_url"]
            ref_filename = ref_url.split("/")[-1]
            ref_path = local_path("uploads", ref_filename) or ""

            if os.path.exists(ref_path):
                story.append(Spacer(1, 12))
                story.append(Paragraph("Reference/Source Image:", styles["Heading4"]))
                add_image_to_story(ref_path, 4 * inch, 3 * inch, story)
                story.append(Spacer(1, 12))

    # 4. Gemini Analysis (Updated for new data format)
    if "gemini" in predictions:
        gemini = predictions["gemini"]
        story.append(Paragraph("AI Analysis", styles["Heading2"]))

        # Caption
        if gemini.get("caption"):
            story.append(Paragraph("<b>✨ Caption:</b>", styles["Heading4"]))
            story.append(Paragraph(report_text(gemini["caption"]), styles["Normal"]))
            story.append(Spacer(1, 6))

        # Overview/Summary (new format: overview, fallback: summary)
        overview_text = gemini.get("overview") or gemini.get("summary") or ""
        if overview_text:
            story.append(Paragraph("<b>📸 Overview:</b>", styles["Heading4"]))
            overview_text = report_text(overview_text.replace("**", ""))
            story.append(Paragraph(overview_text, styles["Normal"]))
            story.append(Spacer(1, 6))

        # Key Details (new format: details)
        details_text = gemini.get("details") or ""
        if details_text:
            story.append(Paragraph("<b>🔍 Key Details:</b>", styles["Heading4"]))
            details_text = report_text(details_text.replace("**", ""))
            story.append(Paragraph(details_text, styles["Normal"]))
            story.append(Spacer(1, 6))

        # Comprehensive Analysis (new format: comprehensive, fallback: detailed_prompt)
        comprehensive_text = gemini.get("comprehensive") or gemini.get("detailed_prompt") or ""
        if comprehensive_text:
            story.append(Paragraph("<b>📝 Detailed Analysis:</b>", styles["Heading4"]))
            comprehensive_text = report_text(comprehensive_text.replace("**", ""))
            story.append(Paragraph(comprehensive_text, styles["Normal"]))
            story.append(Spacer(1, 6))

        # Visual Style (new format)
        style_text = gemini.get("style") or ""
        if style_text:
            story.append(Paragraph("<b>🎨 Visual Style:</b>", styles["Heading4"]))
            style_text = report_text(style_text.replace("**", ""))
            story.append(Paragraph(style_text, styles["Normal"]))
            story.append(Spacer(1, 6))

        # Social Media Post (new format)
        social_text = gemini.get("social_post") or ""
        if social_text:
            story.append(Paragraph("<b>📱 Social Media Post:</b>", styles["Heading4"]))
            story.append(Paragraph(report_text(social_text), styles["Normal"]))
            story.append(Spacer(1, 6))

        # Fun Fact / Did You Notice (new format: fun_fact, fallback: hidden_details)
        fun_fact_text = gemini.get("fun_fact") or gemini.get("hidden_details") or ""
        if fun_fact_text and fun_fact_text != "No specific hidden details noted.":
            story.append(Paragraph("<b>💡 Did You Notice?</b>", styles["Heading4"]))
            fun_fact_text = report_text(fun_fact_text.replace("**", ""))
            story.append(Paragraph(fun_fact_text, styles["Normal"]))
            story.append(Spacer(1, 6))

        # SD Recreation Prompts (new format)
        sd_prompts_text = gemini.get("sd_prompts") or ""
        if sd_prompts_text:
            story.append(Paragraph("<b>🎭 Recreation Prompts:</b>", styles["Heading4"]))
            story.append(Paragraph(report_text(sd_prompts_text), styles["Normal"]))
            story.append(Spacer(1, 6))

    # 4.5 AI Visual Analytics (NEW SECTION)
    if "ai_analytics" in predictions and predictions["ai_analytics"]:
        analytics = predictions["ai_analytics"]
        story.append(Paragraph("📊 AI Visual Analytics", styles["Heading2"]))

        # Key Insights Summary
        key_insights = analytics.get("key_insights", {})
        if key_insights:
            insights_text = []
            if key_insights.get("overall_score"):
                insights_text.append(
                    f"<b>Quality Score:</b> {report_text(key_insights['overall_score'])}%"
                )
            if key_insights.get("resolution_quality"):
                insights_text.append(
                    f"<b>Resolution:</b> {report_text(key_insights['resolution_quality'])}"
                )
            if key_insights.get("mood_summary"):
                mood_emoji = key_insights.get("mood_emoji", "🎭")
                insights_text.append(
                    f"<b>Mood:</b> {report_text(mood_emoji)} {report_text(key_insights['mood_summary'])}"
                )
            if key_insights.get("style_category"):
                insights_text.append(f"<b>Style:</b> {report_text(key_insights['style_category'])}")

            if insights_text:
                story.append(Paragraph("<b>Key Insights:</b>", styles["Heading4"]))
                story.append(Paragraph(" | ".join(insights_text), styles["Normal"]))
                story.append(Spacer(1, 8))

        # Content Detection Table
        content_detection = analytics.get("content_detection", [])
        if content_detection:
            story.append(Paragraph("<b>Content Detection:</b>", styles["Heading4"]))
            data = [["Element", "Detection %"]]
            for item in content_detection:
                label = item.get("label", "Unknown")
                percentage = item.get("percentage", 0)
                data.append([label, f"{percentage}%"])

            t = Table(data, colWidths=[3 * inch, 1.5 * inch])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3B82F6")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 1, colors.lightgrey),
                        ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 8))

        # Quality Metrics Table
        quality_metrics = analytics.get("quality_metrics", [])
        if quality_metrics:
            story.append(Paragraph("<b>Quality Metrics:</b>", styles["Heading4"]))
            data = [["Metric", "Score"]]
            for item in quality_metrics:
                name = item.get("name", "Unknown")
                score = item.get("score", 0)
                data.append([name, f"{score}/100"])

            t = Table(data, colWidths=[3 * inch, 1.5 * inch])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#22C55E")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 1, colors.lightgrey),
                        ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 8))

        # Mood Analysis Table
        mood_analysis = analytics.get("mood_analysis", [])
        if mood_analysis:
            story.append(Paragraph("<b>Mood Analysis:</b>", styles["Heading4"]))
            data = [["Emotion", "Intensity"]]
            for item in mood_analysis:
                emotion = item.get("emotion", "Unknown")
                intensity = item.get("intensity", 0)
                data.append([emotion, f"{intensity}%"])

            t = Table(data, colWidths=[3 * inch, 1.5 * inch])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#A855F7")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 1, colors.lightgrey),
                        ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 8))

        # Technical Metrics Table
        technical_metrics = analytics.get("technical_metrics", [])
        if technical_metrics:
            story.append(Paragraph("<b>Technical Metrics:</b>", styles["Heading4"]))
            data = [["Metric", "Value"]]
            for item in technical_metrics:
                name = item.get("name", "Unknown")
                value = item.get("value", 0)
                data.append([name, f"{value}/100"])

            t = Table(data, colWidths=[3 * inch, 1.5 * inch])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F97316")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 1, colors.lightgrey),
                        ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 12))

    # 5. YOLO Analysis (Objects & Segmentation)
    if "yolo" in predictions:
        for task, result in predictions["yolo"].items():
            story.append(
                Paragraph(f"Object Analysis: {report_text(task.capitalize())}", styles["Heading2"])
            )

            # Annotated Image
            if "processed_image_url" in result:
                proc_filename = result["processed_image_url"].split("/")[-1]
                proc_path = local_path("processed", proc_filename) or ""
                story.append(Paragraph("Annotated Result:", styles["Heading4"]))
                add_image_to_story(proc_path, 5 * inch, 4 * inch, story)
                story.append(Spacer(1, 6))

            # Segmentation Plot
            if "plot_url" in result:
                plot_filename = result["plot_url"].split("/")[-1]
                plot_path = local_path("processed", plot_filename) or ""
                story.append(Paragraph("Segmentation Plot:", styles["Heading4"]))
                add_image_to_story(plot_path, 5 * inch, 4 * inch, story)
                story.append(Spacer(1, 6))

            # Counts Table
            if "detection_counts" in result and result["detection_counts"]:
                story.append(Paragraph("Detected Objects:", styles["Heading4"]))
                data = [["Object Class", "Count"]]
                for label, count in result["detection_counts"].items():
                    data.append([label, str(count)])

                t = Table(data, colWidths=[3 * inch, 1.5 * inch])
                t.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                            ("GRID", (0, 0), (-1, -1), 1, colors.black),
                            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                        ]
                    )
                )
                story.append(t)
                story.append(Spacer(1, 12))

    # 6. Tags
    if tags:
        story.append(Paragraph("🏷️ Detected Tags", styles["Heading2"]))
        tag_list = [
            f"{t['tag_name']} ({t['confidence'] if t['confidence'] else 'AI'})" for t in tags
        ]
        story.append(Paragraph(report_text(", ".join(tag_list)), styles["Normal"]))
        story.append(Spacer(1, 12))

    # 6.5 Imagga Tags (if available with confidence scores)
    if "imagga" in predictions and predictions["imagga"]:
        imagga_tags = predictions["imagga"]
        if isinstance(imagga_tags, list) and len(imagga_tags) > 0:
            story.append(Paragraph("📸 AI Tagging (Imagga)", styles["Heading2"]))
            data = [["Tag", "Confidence"]]
            for tag in imagga_tags:
                name = tag.get("name", "Unknown")
                confidence = tag.get("confidence", 0)
                data.append([name, f"{confidence:.1f}%"])

            t = Table(data, colWidths=[3 * inch, 1.5 * inch])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EC4899")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 1, colors.lightgrey),
                        ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 12))

    # 7. Metadata Table
    if "metadata" in predictions and predictions["metadata"]:
        story.append(Paragraph("Metadata", styles["Heading2"]))
        data = [["Property", "Value"]]
        for section, values in predictions["metadata"].items():
            if isinstance(values, dict):
                for k, v in values.items():
                    data.append(
                        [
                            Paragraph(
                                f"<b>{report_text(section)} - {report_text(k)}</b>",
                                styles["WrapBold"],
                            ),
                            Paragraph(report_text(v), styles["WrapBold"]),
                        ]
                    )

        if len(data) > 1:
            t = Table(data, colWidths=[2.5 * inch, 3.5 * inch])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                        ("GRID", (0, 0), (-1, -1), 1, colors.black),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 12))

    # 8. OCR Text
    if "ocr" in predictions and predictions["ocr"].get("extracted_text"):
        story.append(Paragraph("Extracted Text (OCR)", styles["Heading2"]))

        # --- NEW: Add Annotated Image ---
        if predictions["ocr"].get("annotated_image_url"):
            ocr_img_url = predictions["ocr"]["annotated_image_url"]
            # Convert URL to local path: /processed/filename -> app.config['PROCESSED_FOLDER']/filename
            ocr_img_filename = ocr_img_url.split("/")[-1]
            ocr_img_path = local_path("processed", ocr_img_filename) or ""

            story.append(Paragraph("Annotated Result:", styles["Heading4"]))
            add_image_to_story(ocr_img_path, 6 * inch, 5 * inch, story)
            story.append(Spacer(1, 6))

        # OCR Stats
        ocr_data = predictions["ocr"]
        stats_parts = []
        if ocr_data.get("detection_count") is not None:
            stats_parts.append(f"<b>Detections:</b> {report_text(ocr_data['detection_count'])}")
        if ocr_data.get("time_taken") is not None:
            stats_parts.append(f"<b>Time:</b> {report_text(ocr_data['time_taken'])}s")
        if ocr_data.get("provider"):
            stats_parts.append(f"<b>Provider:</b> {report_text(ocr_data['provider'].capitalize())}")

        if stats_parts:
            story.append(Paragraph(" | ".join(stats_parts), styles["Normal"]))
            story.append(Spacer(1, 6))

        # OCR Text
        ocr_text = report_text(ocr_data["extracted_text"])
        story.append(Paragraph(ocr_text, styles["Normal"]))
        story.append(Spacer(1, 12))

    # 9. Q&A Conversations
    if "qa_history" in predictions and predictions["qa_history"]:
        story.append(Paragraph("Follow-up Questions & Answers", styles["Heading2"]))
        for i, qa in enumerate(predictions["qa_history"], 1):
            story.append(
                Paragraph(
                    f"<b>Q{i}: {report_text(qa.get('question', 'N/A'))}</b>", styles["Normal"]
                )
            )
            answer = report_text(qa.get("answer", "No answer").replace("**", ""))
            story.append(Paragraph(f"A: {answer}", styles["Normal"]))
            story.append(Spacer(1, 8))

    doc.build(story)
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Report_{record_id}.pdf",
        mimetype="application/pdf",
    )
