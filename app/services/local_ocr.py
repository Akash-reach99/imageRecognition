"""Validate on-device OCR and keep a printable copy of its line boxes."""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.services.media import track_temporary


def _region(item, width, height):
    if not isinstance(item, dict):
        raise ValueError
    text = item.get("text")
    box = item.get("box")
    if not isinstance(text, str) or not text.strip() or len(text) > 4096:
        raise ValueError
    if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError
    if any(ord(ch) < 32 or 0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        raise ValueError
    return {"text": text.strip(), "box": box}


def parse_local_ocr(payload, file):
    if not payload or len(payload.encode()) > 450_000:
        raise ValueError
    scan = json.loads(payload)
    if not isinstance(scan, dict) or not isinstance(scan.get("lines"), list):
        raise ValueError
    if len(scan["lines"]) > 1500:
        raise ValueError
    try:
        with Image.open(file.stream) as image:
            width, height = image.size
            if image.getexif().get(274) in (5, 6, 7, 8):
                width, height = height, width
    finally:
        file.stream.seek(0)
    if scan.get("size") != [width, height]:
        raise ValueError
    elapsed = scan.get("elapsed_ms")
    if type(elapsed) is not int or not 0 <= elapsed <= 86_400_000:
        raise ValueError
    lines = []
    for source in scan["lines"]:
        line = _region(source, width, height)
        if not isinstance(source.get("words"), list):
            raise ValueError
        line["words"] = [_region(word, width, height) for word in source["words"]]
        lines.append(line)
    texts = [line["text"] for line in lines]
    return {
        "provider": "Tesseract.js",
        "time_taken": round(elapsed / 1000, 2),
        "size": [width, height],
        "lines": lines,
        "detections": texts,
        "extracted_text": "\n".join(texts),
        "detection_count": len(lines),
        "noisy": scan.get("noisy") is True,
        "retried": scan.get("retried") is True,
    }


def _draw_labels(draw, size, lines, stroke):
    # Dense pages keep just the outlines. The preview can reveal any selected line.
    if len(lines) > 80:
        return
    width, height = size
    font = ImageFont.load_default(size=max(10, min(32, round(max(size) / 85))))
    occupied = [line["box"] for line in lines]
    pad = stroke + 1
    for line in lines:
        left, top, right, bottom = line["box"]
        text = line["text"]
        if len(text) > 48:
            text = text[:45] + "..."
        x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font)
        w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
        start = min(left, width - w)
        for x, y in ((start, top - h - stroke), (right + stroke, top), (start, bottom + stroke)):
            if x < 0 or y < 0 or x + w > width or y + h > height:
                continue
            if any(x < r and x + w > lft and y < b and y + h > t for lft, t, r, b in occupied):
                continue
            draw.rectangle((x, y, x + w - 1, y + h - 1), fill="#066e63")
            draw.text((x + pad - x0, y + pad - y0), text, fill="white", font=font)
            occupied.append((x, y, x + w, y + h))
            break


def save_annotated_image(ocr, original, folder):
    if not ocr["lines"]:
        return
    filename = Path(original).stem + "_ocr.jpg"
    with Image.open(original) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    draw = ImageDraw.Draw(image)
    stroke = max(1, round(max(image.size) / 650))
    for line in ocr["lines"]:
        left, top, right, bottom = line["box"]
        draw.rectangle(
            (left - stroke, top - stroke, right + stroke - 1, bottom + stroke - 1),
            outline="#008779",
            width=stroke,
        )
    _draw_labels(draw, image.size, ocr["lines"], stroke)
    track_temporary("processed", filename)
    image.save(Path(folder) / filename, quality=94)
    ocr["annotated_image_url"] = f"/processed/{filename}"
