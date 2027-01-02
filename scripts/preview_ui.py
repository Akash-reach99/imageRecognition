"""Check responsive pages in Edge with temporary SQLite data and local assets."""

import json
import logging
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

SAMPLE_ANSWER = '**Blue & gold** with "quotes" and <small>literal</small>\n\n- One\n- Two'


def check_generator(page, tmp, errors, origin):
    """Exercise all generation paths with intercepted responses and a real picker."""
    page.set_default_timeout(6500)
    page.goto("/generate")
    assert page.locator("#suite-links a[href='/generate']").count() == 1
    assert page.locator("#suite-links a[href='/edit']").count() == 0
    assert page.evaluate("new Set([...document.querySelectorAll('[id]')].map(e=>e.id)).size === document.querySelectorAll('[id]').length")
    page.click("#photo-tab")
    page.press("#photo-tab", "ArrowRight")
    assert page.get_attribute("#direct-tab", "aria-selected") == "true"
    page.click("[data-sample]")
    page.wait_for_selector("#image-upload-preview")
    assert page.is_hidden("#model-provider") and page.is_hidden(".size-options")
    assert page.is_disabled("#generate-submit-btn")
    page.select_option("#image-style", "cyberpunk")
    assert page.is_enabled("#generate-submit-btn")
    page.click(".edit-ideas button:first-child")
    pending = []
    with page.expect_request("**/edit/ai") as edit:
        page.route("**/edit/ai", lambda route: pending.append(route))
        page.click("#generate-submit-btn")
    page.locator("#generation-busy").wait_for()
    assert "Klein" in page.inner_text("#job-summary")
    assert "Cyberpunk" in page.inner_text("#job-summary")
    page.click("#job-details summary")
    assert "golden hour" in page.inner_text("#job-copy")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    body = edit.value.post_data_buffer
    assert b"reference.png" in body and b"cyberpunk" in body and b"init_image" not in body
    assert b"model_provider" not in body and b"alpine-drive.jpg" not in body
    if "--screens" in sys.argv:
        page.locator("#image-stage").screenshot(path=f"instance/job-{page.viewport_size['width']}.png")
    pending.pop().fulfill(path=str(Path(tmp) / "sample.png"), content_type="image/png")
    page.locator("#generated-image").wait_for()
    assert "Klein" in page.inner_text("#result-meta")
    if page.viewport_size["width"] < 800:
        dock = page.locator(".mobile-dock")
        assert dock.locator("a, button").count() == 5
        assert dock.evaluate("el => el.scrollWidth <= el.clientWidth")
        page.tap("#jump-controls")
        assert page.evaluate("document.activeElement.id") == "direct-tab"
        page.tap("#jump-result")
        assert page.evaluate("document.activeElement.id") == "image-stage"
        page.tap("[data-open-studio]")
        assert "golden hour" in page.input_value("#edit-instruction")
        assert page.is_visible("#generated-image")
    assert page.is_visible("#another")
    assert page.is_hidden("#view-history") and page.is_visible("#view-reference")
    with page.expect_download() as download:
        page.click("#download-generated-image-btn")
    assert download.value.suggested_filename == "edited-photo.png"
    page.click("#open-editor")
    page.locator("#photo-canvas").wait_for()
    assert page.input_value("#output-width") == "120"
    page.click("[data-ratio='4:5']")
    page.click("#direct-tab")
    assert "golden hour" in page.input_value("#edit-instruction")
    page.click("#editor-tab")
    assert page.is_visible("#photo-canvas")
    page.click("#start-over-edit-btn")
    page.click("#photo-tab")
    page.click("#edit-source")
    page.locator("#photo-canvas").wait_for()
    assert int(page.input_value("#output-width")) > 120
    page.click("#photo-tab")
    assert page.is_visible("#model-provider") and page.is_hidden("#edit-instruction")
    assert page.is_checked("#variation-count [value='1']")
    assert page.locator("#variation-count input").count() == 3
    requests = []

    def variation(route):
        requests.append(route.request.post_data_buffer)
        route.fulfill(json={
            "generated_image_url": f"/uploads/sample.png?v={len(requests)}",
            "model_provider": "cloudflare_flux",
            "original_image_url": "/uploads/sample.png", "history_id": len(requests),
        })

    endpoint = "**/generate-image-from-image"
    page.route(endpoint, variation)
    page.click("#variation-count label:last-child")
    assert "3 variations" in page.inner_text("#generate-submit-btn")
    assert "3 images" in page.inner_text("#request-plan")
    page.click(".extra-options summary")
    page.check("[name=ai_tags]")
    assert "3 AI tag requests" in page.inner_text("#request-plan")
    page.uncheck("[name=ai_tags]")
    page.click(".extra-options summary")
    page.click("#generate-submit-btn")
    page.locator("#variation-gallery button:nth-child(3)").wait_for()
    assert len(requests) == 3 and b"regenerate" not in requests[0]
    assert all(b"regenerate" in body for body in requests[1:])
    assert all(b"alpine-drive.jpg" in body and b"golden hour" not in body for body in requests)
    page.click("#variation-gallery button:nth-child(2)")
    assert page.get_attribute("#view-history", "href") == "/history/2"
    assert page.get_attribute("#open-image", "href").endswith("?v=2")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if "--screens" in sys.argv:
        page.locator("#variation-gallery").screenshot(path=f"instance/variations-{page.viewport_size['width']}.png")

    page.route(endpoint, lambda route: pending.append(route), times=1)
    with page.expect_request(endpoint):
        page.click("#another")
    assert "1 of 3" in page.inner_text("#job-phase")
    page.click("#stop-batch")
    variation(pending.pop())
    page.locator("#generation-busy").wait_for(state="hidden")
    assert len(requests) == 4 and page.is_hidden("#variation-gallery")

    page.click("#variation-count label:nth-of-type(2)")
    page.route(endpoint, lambda route: route.fulfill(status=429, json={"error": "Quota reached"}), times=1)
    page.route(endpoint, variation, times=1)
    page.click("#generate-submit-btn")
    page.locator("#generate-error").wait_for()
    assert "1 of 2 ready. Quota reached" in page.inner_text("#generate-error")
    errors.remove(f"429 {origin}/generate-image-from-image")  # Intentional second response above.
    assert page.get_attribute("#view-history", "href") == "/history/5"
    page.click("#text-tab")
    assert page.is_hidden("#variation-count")
    page.fill("#prompt", "a bird")
    rewrites = []

    def rewrite(route):
        rewrites.append(route.request.post_data_json)
        route.fulfill(json={"prompt": "a bird at dusk"})

    page.route("**/generate-prompt-idea", rewrite)
    page.click("#enhance")
    page.locator("#undo").wait_for()
    page.click("#undo")
    assert page.input_value("#prompt") == "a bird"
    page.click("#enhance")
    assert page.input_value("#prompt") == "a bird at dusk"
    assert rewrites == [{"idea": "a bird", "style": "cyberpunk", "aspect": "square"}]
    page.route("**/generate-image", lambda route: route.fulfill(json={
        "image_url": "/uploads/sample.png", "model_provider": "cloudflare_flux",
    }))
    with page.expect_request("**/generate-image") as generation:
        page.click("#generate-submit-btn")
    assert b"init_image" not in generation.value.post_data_buffer
    page.locator("#generation-busy").wait_for(state="hidden")
    page.click("#direct-tab")
    assert page.get_attribute("#direct-tab", "aria-selected") == "true"
    assert page.is_hidden("#another") and page.is_visible("#download-generated-image-btn")
    page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if "--screens" in sys.argv:
        page.wait_for_timeout(300)
        page.screenshot(path=f"instance/generator-{page.viewport_size['width']}.png", full_page=True)
    page.route("**/edit/ai", lambda route: route.fulfill(
        status=429, headers={"Retry-After": "60"}, json={"error": "Wait a minute."}
    ), times=1)
    page.click("#generate-submit-btn")
    page.locator("#generate-error").wait_for()
    errors.remove(f"429 {origin}/edit/ai")
    page.click("#generate-submit-btn")
    page.locator("#generate-error", has_text="seconds before editing again").wait_for()
    assert not pending
    assert "golden hour" in page.input_value("#edit-instruction")
    assert page.is_visible("#generated-image")
    print("Generator checks passed", page.viewport_size["width"])


def check_ai_text(page):
    """Exercise the live and saved rendering paths without contacting a provider."""
    page.goto("/analyzer")
    page.route("**/ask", lambda route: route.fulfill(json={"answer": SAMPLE_ANSWER}))
    page.route(
        "**/analyze",
        lambda route: route.fulfill(
            json={
                "filename": "sample.png",
                "original_image_url": "/uploads/sample.png",
                "metadata": {"Camera": "<em>Lens</em>"},
                "results": {
                    "gemini": {"details": SAMPLE_ANSWER, "style": "A **portrait**"},
                    "imagga": [{"name": "<em>Blue</em>", "confidence": 88}],
                },
            }
        ),
    )
    try:
        page.click("[data-sample]")
        page.click("#analyze-btn")
        page.locator("#gemini-details-content strong").wait_for(state="attached", timeout=6000)
        assert page.text_content("#gemini-style-content strong") == "portrait"
        assert page.text_content("#tags-container .tag-pill-name") == "<em>Blue</em>"
        assert page.locator(".metadata-list em, #tags-container em").count() == 0
        page.fill("#question", "What colors?")
        page.click("#ask-form button[type=submit]")
        page.locator("#answer-text strong").wait_for(timeout=5000)
        for container in ("#answer-text", "#gemini-details-content"):
            check_formatted_answer(page.locator(container))
        page.goto("/history/1")
        check_formatted_answer(page.locator(".qa-answer-text"))
        check_formatted_answer(page.locator("div.simple-text").first)
        page.evaluate("""() => {
            const node = document.querySelector('.qa-answer-text');
            window.renderAIText(node, '[Label](https://example.org) ![Photo](photo.png)');
        }""")
        assert page.locator(".qa-answer-text a, .qa-answer-text img").count() == 0
        assert page.text_content(".qa-answer-text") == "Label Photo"
        page.evaluate("""() => {
            window.marked = undefined;
            window.renderAIText(document.querySelector('.qa-answer-text'), '<em>Plain</em>');
        }""")
        assert page.text_content(".qa-answer-text") == "<em>Plain</em>"
    finally:
        page.unroute("**/ask")
        page.unroute("**/analyze")
    print("Analyzer and saved AI text checks passed")


def check_formatted_answer(container):
    assert container.locator("strong").text_content(timeout=4000) == "Blue & gold"
    assert container.locator("li").count() == 2
    assert container.locator("small").count() == 0
    assert '"quotes" and <small>literal</small>' in container.text_content()


def check_local_ocr(page):
    """Exercise the actual local worker and the private, printable annotation."""
    page.set_viewport_size({"width": 1440, "height": 920})
    page.goto("/analyzer#text")
    # Revisiting the same hash after a metadata scan keeps the last manual choice.
    page.click("[data-tasks=ocr]")
    page.click("[data-sample]")
    assert "No external upload" in page.inner_text("#analysis-note")
    with page.expect_response("**/analyze", timeout=45000) as response:
        page.click("#analyze-btn")
    assert response.value.ok, response.value.status
    data = response.value.json()["results"]["ocr"]
    assert data["provider"] == "Tesseract.js" and data["size"] == [1752, 897]
    assert "Finish the science assignment" in data["extracted_text"] and len(data["lines"]) == 3, (
        data
    )
    page.locator("#ocr-results").wait_for()
    page.locator("#ocr-photo").evaluate("img => img.decode()")
    overlay = page.locator("#ocr-overlay rect")
    assert overlay.count() == 3
    labels = page.locator("#ocr-captions span")
    labels.first.wait_for(state="visible")
    assert "Finish the science assignment" in page.inner_text("#ocr-captions")
    page.click("#ocr-labels")
    assert labels.count() == 0 and overlay.count() == 3
    page.click("#ocr-labels")
    assert labels.count() == 3
    assert page.get_attribute("#ocr-copy-all", "data-clipboard-text") == data["extracted_text"]
    assert page.locator("#ocr-copy-all").evaluate(
        "btn => getComputedStyle(btn).backgroundColor !== 'rgba(0, 0, 0, 0)'"
    )
    page.click("#ocr-detections-list > div:nth-child(2) button:first-child")
    assert page.locator("#ocr-overlay .selected").count() == 1
    assert page.locator("#ocr-captions .selected").inner_text() == data["lines"][1]["text"]
    page.click("#ocr-copy-all")
    page.click("#ocr-edit")
    page.fill("#ocr-draft", "My correction")
    assert page.get_attribute("#ocr-copy-all", "data-clipboard-text") == "My correction"
    assert "Copy edits" in page.inner_text("#ocr-copy-all")
    page.fill("#ocr-draft", data["extracted_text"])
    page.click("#ocr-edit")
    if "--screens" in sys.argv:
        page.locator("#ocr-results").screenshot(
            path="instance/ocr-lines.png", animations="disabled"
        )
    page.click("[data-ocr-mode=words]")
    assert overlay.count() >= 8
    assert page.request.get(data["annotated_image_url"]).ok
    page.set_viewport_size({"width": 390, "height": 860})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if "--screens" in sys.argv:
        page.locator("#ocr-results").screenshot(
            path="instance/ocr-words.png", animations="disabled"
        )
    page.click("[data-ocr-mode=off]")
    assert overlay.count() == 0 and labels.count() == 0
    page.click("#ocr-detections-list button:first-child")
    assert overlay.count() == 3
    print("Local OCR", data["detection_count"], "lines in", data["time_taken"], "seconds")
    if "--ocr-only" in sys.argv:
        page.set_viewport_size({"width": 1440, "height": 920})
        page.click("#reuse-photo")
        sent = []
        page.on("request", lambda req: sent.append(req.url) if req.method == "POST" else None)
        page.route("**/tesseract/worker.min.js", lambda route: route.abort())
        page.click("#analyze-btn")
        page.locator("#error-message").wait_for(state="visible", timeout=15000)
        assert "Local OCR" in page.inner_text("#error-message")
        assert not sent and page.is_enabled("#analyze-btn")
        page.unroute("**/tesseract/worker.min.js")
        page.goto("/analyzer#objects")
        page.click("[data-sample]")
        with page.expect_response("**/analyze", timeout=90000) as objects:
            page.click("#analyze-btn")
        assert objects.value.ok, objects.value.status
        yolo = objects.value.json()["results"]["yolo"]["detection"]
        print("YOLO detection", yolo["detection_counts"])
        assert yolo["total_objects"] > 0
        image = page.locator(
            '#yolo-vision-analysis img[src="' + yolo["processed_image_url"] + '"]'
        ).first
        image.wait_for()
        image.evaluate("img => img.decode()")
        if "--screens" in sys.argv:
            image.screenshot(path="instance/ocr-object-check.png", animations="disabled")


def check_palette(page, tmp):
    """Verify the palette, map and site preview without contacting providers."""
    from PIL import Image

    page.set_default_timeout(6000)
    page.goto("/palette_generator")
    page.locator("#palette-container button").first.wait_for()
    posts = []
    page.on("request", lambda req: posts.append(req.url) if req.method == "POST" else None)
    for width in (1440, 980, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if "--screens" in sys.argv and width in (1440, 390):
            page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
            page.screenshot(
                path=f"instance/palette-{width}.png", full_page=width == 1440, animations="disabled"
            )
        for fmt in ("RGB", "HSL", "HEX"):
            page.click(f"[data-format={fmt}]")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, fmt)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.locator("#palette-container button[aria-pressed=true]").click()
    assert page.locator(".map-frame canvas").is_visible()
    if "--screens" in sys.argv:
        page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
        page.locator(".palette-layout").screenshot(
            path="instance/palette-map.png", animations="disabled"
        )
    page.click("#original")
    assert not page.locator(".map-frame canvas").is_visible()
    split = Image.new("RGBA", (100, 50), "red")
    split.paste("blue", (60, 0, 80, 50))
    split.paste((0, 0, 0, 0), (80, 0, 100, 50))
    split.save(Path(tmp) / "split.png")
    page.set_input_files("#file", str(Path(tmp) / "split.png"))
    page.locator("#palette-container button", has_text="75%").wait_for()
    assert page.locator("#palette-container button").count() == 2
    page.locator("#palette-container button", has_text="25%").click()
    assert "#0000FF" in page.inner_text(".palette-status")
    assert page.locator("#theme-roles dd").nth(2).inner_text() == "#0000FF"
    page.click("#theme-dark")
    assert page.get_attribute("#theme-dark", "aria-pressed") == "true"
    page.locator("#theme-colors button").first.click()
    assert "#FF0000" in page.inner_text(".palette-status")
    page.click("#copy-theme")
    page.locator("#theme-status:not(:empty)").wait_for()
    if page.is_visible("#theme-manual"):
        assert "--site-accent: #FF0000" in page.input_value("#theme-manual")
    page.click("#image-preview")
    assert page.inner_text(".palette-status").startswith("Picked #")
    assert not posts, "Local palette actions must not upload the image"
    page.set_input_files("#file", str(Path(tmp) / "sample.png"))
    page.locator("#palette-container button").nth(2).wait_for()
    with page.expect_response("**/palette") as response:
        page.click("#palette-submit-btn")
    assert response.value.ok
    page.get_by_text("Refined palette").wait_for()
    page.click("#isolate")
    assert page.locator(".map-frame canvas").is_visible()
    page.click(".theme-button")
    assert page.get_attribute("html", "data-theme") == "dark"
    page.click(".theme-button")
    Image.new("RGBA", (5, 5), (0, 0, 0, 0)).save(Path(tmp) / "empty.png")
    page.set_input_files("#file", str(Path(tmp) / "empty.png"))
    page.get_by_text("No opaque colors", exact=False).wait_for()
    assert not page.is_visible("#website-theme")
    assert not page.is_visible("#refine-tools")


def check_palette_touch(touch):
    touch.goto("/palette_generator")
    touch.locator("#palette-container button").last.wait_for()
    touch.locator("#palette-container button").last.tap()
    touch.locator("#map-shortcuts button").first.tap()
    assert touch.locator("#palette-container button").first.get_attribute("aria-pressed") == "true"
    assert touch.locator(".map-frame canvas").is_visible()
    touch.tap("#original")
    assert not touch.is_visible("#map-shortcuts")
    touch.tap("#image-preview")
    assert touch.inner_text(".palette-status").startswith("Picked #")
    touch.tap('a[href="#website-theme"]')
    touch.tap("#theme-dark")
    assert touch.get_attribute("#theme-dark", "aria-pressed") == "true"
    touch.tap("#copy-theme")
    touch.locator("#theme-status:not(:empty)").wait_for()


def check_ai_editor(page, tmp, mobile=False):
    """Exercise the real upload route with a synthetic result and no provider traffic."""
    from PIL import Image

    select = page.tap if mobile else page.click
    page.goto("/edit")
    select("[data-sample]:visible")
    select("[data-ratio='4:5']")
    before = page.locator("#photo-canvas").evaluate("el => el.toDataURL()")
    select("#ai-mode")
    assert page.is_disabled("#ai-submit")
    select("#ai-form [data-idea]:first-child")
    assert page.input_value("#ai-prompt")
    page.fill("#ai-prompt", "Make it green")
    page.route("**/edit/ai", lambda route: route.fulfill(
        status=200, content_type="text/html", body="<html>bad response</html>"
    ), times=1)
    select("#ai-submit")
    page.locator("#error-message").wait_for()
    assert "No valid preview" in page.inner_text("#error-message")
    assert page.input_value("#ai-prompt") == "Make it green"
    assert page.locator("#photo-canvas").evaluate("el => el.toDataURL()") == before
    target = Path(tmp) / "ai-result.png"
    Image.new("RGB", (400, 500), "green").save(target)
    if "--screens" in sys.argv:
        page.screenshot(path=f"instance/ai-editor-{page.viewport_size['width']}.png")
    with patch("app.routes.editor.edit_with_cloudflare", return_value=target.read_bytes()) as edit:
        for action in ("discard", "apply"):
            select("#ai-submit")
            page.locator("#ai-review").wait_for(state="visible", timeout=6000)
            assert edit.call_args.args[1] == "Make it green"
            assert page.is_visible("#ai-preview") and not page.is_visible("#photo-canvas")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            select("#ai-before")
            assert page.locator("#photo-canvas").evaluate("el => el.toDataURL()") == before
            select("#ai-after")
            select("#ai-" + action)
            if action == "discard":
                assert page.input_value("#ai-prompt") == "Make it green"
                assert page.locator("#photo-canvas").evaluate("el => el.toDataURL()") == before
        assert edit.call_count == 2
    with page.expect_download() as saved:
        select("#download-edited-btn")
    with Image.open(saved.value.path()) as png:
        assert png.size == (400, 500) and png.convert("RGB").getpixel((0, 0)) == (0, 128, 0)
    select("#reset-photo")
    select("[data-ratio='4:5']")
    assert page.locator("#photo-canvas").evaluate("el => el.toDataURL()") == before
    select("#ai-mode")
    assert not page.input_value("#ai-prompt")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def preview():
    # Concurrent media requests need independent SQLite connections in the test server.
    with tempfile.TemporaryDirectory() as tmp:
        _preview(tmp)


def _preview(tmp):
    os.environ.pop("IMAGE_SUITE_DATABASE_URL", None)
    os.environ.pop("IMAGE_SUITE_VERCEL_PREVIEW", None)
    database_url = "sqlite:///" + (Path(tmp) / "accounts.db").as_posix()
    os.environ.update(
        DATABASE_URL=database_url,
        SECRET_KEY="ui-preview",
        CLOUDINARY_CLOUD_NAME="",
        CLOUDINARY_API_KEY="",
        CLOUDINARY_API_SECRET="",
        AI_PROVIDER="groq",
    )
    from PIL import Image

    from app import app, db, initialize
    from app.history_db import get_db_connection
    from app.models import User

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    Path(app.instance_path).mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        app.config.update(
            TESTING=True,
            VERCEL_PREVIEW="--vercel-only" in sys.argv,
            DB_PATH=str(Path(tmp) / "history.db"),
            UPLOAD_FOLDER=tmp,
            GENERATED_FOLDER=tmp,
            PROCESSED_FOLDER=tmp,
        )
        initialize()
        with app.app_context():
            assert str(db.engine.url) == database_url
            user = User(id=1, username="Alex", email="demo@example.org", is_admin=True)
            user.set_password("preview-only")
            db.session.add(user)
            db.session.commit()
        image = Image.new("RGB", (120, 80))
        image.putdata([(i % 120 * 2, i // 120 * 3, 155) for i in range(9600)])
        image.save(Path(tmp) / "sample.png")
        conn = get_db_connection()
        with conn:
            conn.execute(
                "INSERT INTO upload_history (user_id,filename,predictions) VALUES (1,'sample.png',?)",
                (
                    json.dumps(
                        {
                            "qa_history": [{"question": "What colors?", "answer": SAMPLE_ANSWER}],
                            "gemini": {"details": SAMPLE_ANSWER},
                        }
                    ),
                ),
            )
        conn.close()
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            origin = f"http://127.0.0.1:{server.server_port}"
            page = browser.new_page(base_url=origin)
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            errors = set()
            page.on("pageerror", lambda error: errors.add(str(error)[:120]))

            def check_response(response):
                if response.status >= 400:
                    errors.add(f"{response.status} {response.url}")

            page.on("response", check_response)

            def touch_preview():
                touch = browser.new_page(
                    base_url=origin,
                    is_mobile=True,
                    has_touch=True,
                    viewport={"width": 390, "height": 844},
                )
                touch.set_default_timeout(6000)
                touch.on("pageerror", lambda error: errors.add(str(error)[:120]))
                touch.on("response", check_response)
                touch.route(
                    "**/*",
                    lambda route: (
                        route.continue_()
                        if route.request.url.startswith(origin + "/")
                        else route.abort()
                    ),
                )
                touch.goto("/login")
                touch.fill("#username", "Alex")
                touch.fill("#password", "preview-only")
                touch.tap("#form-password-login button")
                touch.wait_for_url("**/dashboard")
                return touch

            def check(path):
                page.goto(path)
                page.wait_for_timeout(140)
                name = path.strip("/").replace("/", "-") or "home"
                width = page.viewport_size["width"]
                extra = page.evaluate("document.documentElement.scrollWidth-innerWidth")
                if extra > 1:
                    errors.add(f"{name} at {width} overflows by {extra}")
                if "--screens" in sys.argv and width in (390, 1440):
                    page.screenshot(
                        path=f"instance/{name}-{width}.png",
                        animations="disabled",
                        full_page=path in ("/", "/dashboard"),
                    )

            for width in (320, 768, 1440, 390):
                page.set_viewport_size({"width": width, "height": 900})
                for path in ["/", "/about", "/register", "/login"]:
                    check(path)
            page.goto("/")
            page.locator("button[data-view=palette]").click()
            assert page.locator(".demo-colors").is_visible()
            page.locator(".demo-expand").click()
            assert page.locator(".demo-dialog").is_visible()
            page.keyboard.press("Escape")
            page.locator(".demo-stage > .demo").wait_for()
            for view in ("mono", "original", "objects"):
                page.locator(f"button[data-view={view}]").click()
                assert page.locator(".demo").get_attribute("data-view") == view
            assert page.locator(".demo img").evaluate("img => img.naturalWidth") > 0
            page.locator("#suite-menu").click()
            assert page.locator("#suite-links").is_visible()
            page.keyboard.press("Escape")
            page.locator(".theme-button").click()
            if "--screens" in sys.argv:
                page.screenshot(path="instance/home-dark.png", animations="disabled")
            page.locator(".hero-actions .suite-cta").click()
            page.locator("#form-password-login").wait_for()
            assert page.url == origin + "/login?next=/analyzer", page.url
            page.locator('html[data-theme="dark"]').wait_for(timeout=5000)
            page.locator(".theme-button").click()
            page.fill("#username", "Alex")
            page.fill("#password", "preview-only")
            page.locator("#form-password-login button").click()
            page.wait_for_url("**/analyzer", timeout=5000)
            if "--generator-only" in sys.argv:
                page.set_viewport_size({"width": 1440, "height": 920})
                check_generator(page, tmp, errors, origin)
                touch = touch_preview()
                touch.set_viewport_size({"width": 320, "height": 720})
                check_generator(touch, tmp, errors, origin)
                assert not errors, errors
                return
            if "--vercel-only" in sys.argv:
                page.goto("/analyzer#objects")
                page.click("[data-tasks=all]")
                selected = page.locator('[name="tasks"]:checked').evaluate_all(
                    "items => items.map(item => item.value)"
                )
                assert set(selected) == {"metadata", "gemini_description", "imagga_tags"}
                assert not page.locator('[data-tasks="ocr"], [data-tasks="detection"]').count()
                page.goto("/edit")
                page.click("#editor-start [data-sample]")
                page.locator("#ai-mode").wait_for(state="visible", timeout=6000)
                assert page.is_hidden("#remove-bg")
            if "--ai-edit-only" in sys.argv or "--vercel-only" in sys.argv:
                page.set_viewport_size({"width": 1440, "height": 900})
                check_ai_editor(page, tmp)
                touch = touch_preview()
                touch.set_viewport_size({"width": 320, "height": 680})
                check_ai_editor(touch, tmp, mobile=True)
                assert not errors, errors
                print("AI editor desktop and touch checks passed")
                return
            if "--palette-only" in sys.argv:
                check_palette(page, tmp)
                touch = touch_preview()
                check_palette_touch(touch)
                assert not errors, errors
                print("Palette checks passed")
                return
            if "--ocr-only" not in sys.argv:
                check_ai_text(page)
                if "--ai-text-only" in sys.argv:
                    assert not errors, errors
                    return
            if "--ocr-only" in sys.argv:
                check_local_ocr(page)
                assert not errors, errors
                return
            for width in (320, 768, 1440, 390):
                page.set_viewport_size({"width": width, "height": 900})
                for path in [
                    "/dashboard",
                    "/analyzer",
                    "/palette_generator",
                    "/edit",
                    "/generate",
                    "/history",
                    "/history/1",
                    "/storage",
                    "/admin",
                ]:
                    check(path)
            page.goto("/dashboard")
            page.locator(".recent-images img").first.evaluate(
                "img => img.src = 'data:image/png,invalid'"
            )
            page.locator(".recent-unavailable").first.wait_for(state="visible", timeout=3000)
            page.goto("/analyzer")
            page.set_default_timeout(5000)
            page.keyboard.press("Control+k")
            page.fill("#tool-query", "ocr")
            page.press("#tool-query", "Enter")
            page.wait_for_url("**/analyzer#text")
            page.locator("[data-tasks=ocr][aria-pressed=true]").wait_for()
            assert page.locator("[name=tasks]:checked").count() == 1 and page.is_checked(
                "[value=ocr]"
            )
            page.click("[data-tasks=metadata]")
            page.click(".pick-recent")
            page.click(".pick-library button")
            with page.expect_response("**/analyze") as analysis:
                page.click("#analyze-btn")
            assert analysis.value.ok
            page.locator("#results-section").wait_for()
            page.locator("#original-image").evaluate("img => img.decode()")
            assert "File details" in page.inner_text("#results-summary-card")
            assert "Objects" not in page.inner_text("#results-summary-card")
            page.wait_for_timeout(400)
            if "--screens" in sys.argv:
                page.screenshot(path="instance/file-info.png", animations="disabled")
            page.click("#reuse-photo")
            assert page.is_enabled("#analyze-btn")
            page.keyboard.press("Control+k")
            page.fill("#tool-query", "ocr")
            page.press("#tool-query", "Enter")
            assert page.is_checked("[value=ocr]")
            page.click("[data-tasks=metadata]")
            page.click("#analyze-btn")
            page.click("#start-over-btn")
            assert page.is_disabled("#analyze-btn")
            check_local_ocr(page)
            page.goto("/palette_generator")
            uploads = []
            page.on(
                "request", lambda req: uploads.append(req.url) if req.method == "POST" else None
            )
            page.set_input_files("#file", str(Path(tmp) / "sample.png"))
            page.locator("#palette-container button").first.wait_for()
            assert not uploads, "Instant palette should work without an upload"
            page.click("[data-format=RGB]")
            assert page.locator("#palette-container button").first.inner_text().startswith("rgb(")
            page.click("#copy-css-btn")
            page.locator(".copy-status:not(:empty)").wait_for()
            with page.expect_response("**/palette", timeout=6000) as response:
                page.click("#palette-submit-btn")
            assert len(response.value.json()["palette"]) == 10
            page.get_by_text("Refined palette").wait_for()
            page.goto("/generate")
            assert page.is_disabled("#generate-submit-btn")
            assert page.input_value("#model-provider") == "auto"
            assert "Cloudflare" in page.inner_text("#provider-hint")
            page.select_option("#model-provider", "pollinations_flux")
            assert "Pollinations FLUX" in page.inner_text("#provider-hint")
            page.select_option("#model-provider", "cloudflare_flux")
            page.click(".size-options label:has([value=portrait])")
            assert "cropped" in page.inner_text("#provider-hint")
            page.select_option("#model-provider", "auto")
            page.click(".size-options label:has([value=square])")
            page.click("[data-label='Flowers']")
            page.click("#use-idea")
            assert "poppies" in page.input_value("#prompt")
            page.click("#undo")
            assert not page.input_value("#prompt")
            page.route(
                "**/generate-prompt-idea",
                lambda route: route.fulfill(json={"prompt": "Improved alpine scene"}),
            )
            page.route(
                "**/generate-image",
                lambda route: route.fulfill(
                    json={
                        "image_url": "/uploads/sample.png",
                        "history_id": 1,
                        "model_provider": "pollinations_turbo",
                    }
                ),
            )
            page.route(
                "**/generate-image-from-image",
                lambda route: route.fulfill(
                    json={
                        "original_image_url": "/uploads/sample.png",
                        "generated_image_url": "/uploads/sample.png",
                        "model_provider": "pollinations_flux",
                        "fallback_used": True,
                    }
                ),
            )
            page.click('[data-tab="image-to-image"]')
            page.click("[data-sample]")
            with page.expect_request("**/generate-image-from-image") as generation:
                page.click("#generate-submit-btn")
            assert b'filename="alpine-drive.jpg"' in generation.value.post_data_buffer
            page.locator("#generated-image").wait_for()
            assert "Pollinations FLUX (backup)" in page.inner_text("#result-meta")
            assert page.input_value("#model-provider") == "auto"
            page.locator('[data-tab="text-to-image"]').click()
            page.click("#suggest")
            assert "poppies" in page.input_value("#prompt")
            page.click("#enhance")
            page.wait_for_function(
                "document.querySelector('#prompt').value === 'Improved alpine scene'"
            )
            page.select_option("#model-provider", "pollinations_turbo")
            page.click(".size-options label:has([value=portrait])")
            with page.expect_request("**/generate-image") as gen:
                page.click("#generate-submit-btn")
            assert all(
                v in gen.value.post_data_buffer
                for v in [b"portrait", b"Improved alpine scene", b"pollinations_turbo"]
            )
            assert b"init_image" not in gen.value.post_data_buffer
            page.locator("#view-history").wait_for()
            assert "Pollinations Z-Image Turbo" in page.inner_text("#result-meta")
            assert "backup" not in page.inner_text("#result-meta")
            page.click("#edit-generated-image-btn")
            page.fill("#overlay", "Trip")
            page.select_option("#filter", "sepia(1)")
            page.locator("#image-editor-canvas").click()
            with page.expect_download() as download:
                page.click("#download-generated-image-btn")
            assert download.value.suggested_filename == "edited.png"
            page.click("#reset-edits")
            assert page.input_value("#overlay") == ""
            page.route(
                "**/generate-image",
                lambda route: route.fulfill(json={"error": "Check your Quest balance."}),
            )
            page.click("#another")
            page.locator("#generate-error").wait_for()
            assert page.is_visible("#generated-image") or page.is_visible("#image-editor-canvas")
            page.locator("#theme-switcher").check(force=True)
            page.goto("/dashboard")
            if "--screens" in sys.argv:
                page.screenshot(path="instance/dashboard-dark.png", animations="disabled")
            touch = touch_preview()
            touch.tap(".mobile-dock [data-find-tools]")
            if "--screens" in sys.argv:
                touch.screenshot(path="instance/tools-touch.png", animations="disabled")
            for query, path in [
                ("photo ka bg hatao", "/generate#editor"),
                ("text nikalo", "/analyzer#text"),
                ("rang", "/palette_generator"),
            ]:
                touch.fill("#tool-query", query)
                assert touch.locator(".finder-list a:visible").first.get_attribute("href") == path
            touch.fill("#tool-query", "")
            touch.tap(".finder-list a[href='/analyzer#objects']")
            touch.wait_for_url("**/analyzer#objects")
            touch.locator("[data-tasks=detection][aria-pressed=true]").wait_for()
            assert touch.is_checked("[value=detection]")
            assert touch.is_visible(".camera-action")
            if "--screens" in sys.argv:
                touch.screenshot(path="instance/analyzer-touch.png", animations="disabled")
            touch.tap(".custom-jobs")
            touch.tap(".job-grid label:has([value=metadata])")
            assert touch.is_checked("[value=metadata]")
            touch.goto("/palette_generator")
            touch.tap("[data-sample]")
            touch.locator("#palette-container button").first.wait_for()
            touch.tap("#image-preview")
            assert touch.inner_text(".palette-status").startswith("Picked #")
            if "--screens" in sys.argv:
                touch.screenshot(path="instance/palette-touch.png", animations="disabled")
            cutout_requests = []

            def mock_cutout(route):
                cutout_requests.append(route.request.method)
                route.fulfill(json={"processed_image_url": "/static/showcase/alpine-cutout.png"})

            touch.route("**/edit/remove-bg", mock_cutout)
            touch.route(
                "**/generate-image",
                lambda route: route.fulfill(
                    json={"image_url": "/static/showcase/alpine-drive.jpg"}
                ),
            )
            touch.goto("/generate")
            touch.tap("#suggest")
            touch.tap("#generate-submit-btn")
            touch.tap("#edit-generated-image-btn")
            touch.fill("#overlay", "Alpine drive")
            touch.tap("#image-editor-canvas")
            assert touch.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if "--screens" in sys.argv:
                touch.screenshot(path="instance/quick-edit-touch.png", animations="disabled")
            touch.goto("/edit")
            touch.tap("#split", position={"x": 35, "y": 48})
            assert int(touch.input_value("#split")) < 50
            touch.set_viewport_size({"width": 320, "height": 680})
            assert touch.evaluate("document.documentElement.scrollWidth <= innerWidth")
            touch.tap("#editor-start [data-sample]")
            touch.locator("#download-edited-btn").wait_for()
            assert touch.evaluate("document.documentElement.scrollWidth <= innerWidth")
            touch.tap("[data-ratio='4:5']")
            touch.fill("#output-width", "320")
            assert touch.input_value("#output-height") == "400"
            touch.fill("#output-height", "500")
            assert touch.input_value("#output-width") == "400"
            touch.fill("#output-width", "10000")
            assert touch.is_disabled("#download-edited-btn")
            touch.fill("#output-width", "320")

            def export_png():
                with touch.expect_download() as saved:
                    touch.tap("#download-edited-btn")
                with Image.open(saved.value.path()) as png:
                    assert png.size == (320, 400) and png.format == "PNG"
                    return png.convert("RGBA")

            original = export_png()
            assert not cutout_requests
            touch.tap("#remove-bg")
            touch.locator("#background-options").wait_for()
            assert export_png().getpixel((0, 0))[3] == 0
            touch.tap("[data-fill='#182237']")
            assert export_png().getpixel((0, 0)) == (24, 34, 55, 255)
            touch.fill("#custom-fill", "#ee4455")
            assert export_png().getpixel((0, 0)) == (238, 68, 85, 255)
            touch.tap("#restore-bg")
            assert export_png().tobytes() == original.tobytes()
            touch.tap("#remove-bg")
            assert cutout_requests == ["POST"]
            assert touch.evaluate("document.documentElement.scrollWidth <= innerWidth")
            touch.tap("[aria-label=Sky]")
            assert touch.locator("#photo-canvas").bounding_box()["y"] > 60
            if "--screens" in sys.argv:
                touch.screenshot(path="instance/editor-touch.png", animations="disabled")
            touch.tap("#reset-photo")
            assert touch.get_attribute("[data-ratio=Original]", "aria-pressed") == "true"
            assert touch.is_visible("#remove-bg")
            touch.tap("#start-over-edit-btn")
            assert touch.is_visible("#editor-start .photo-target")
            touch.close()
            if "--layout-only" in sys.argv:
                print("Browser findings:", sorted(errors))
                if errors:
                    raise SystemExit(1)
                return
            page.set_default_timeout(60000)
            page.set_viewport_size({"width": 1440, "height": 900})
            page.goto("/edit")
            page.focus("#split")
            page.keyboard.press("ArrowRight")
            assert page.input_value("#split") == "51"
            page.click("#editor-start [data-sample]")
            page.click("[data-ratio='1:1']")
            page.focus("#edit-zoom")
            page.keyboard.press("ArrowRight")
            assert page.input_value("#edit-zoom") == "101"
            previous = page.evaluate("document.querySelector('#photo-canvas').toDataURL()")
            page.press("#photo-canvas", "ArrowRight")
            assert page.evaluate("document.querySelector('#photo-canvas').toDataURL()") != previous
            box = page.locator("#photo-canvas").bounding_box()
            page.mouse.move(box["x"] + box["width"] * 0.8, box["y"] + 120)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] * 0.45, box["y"] + 120, steps=4)
            page.mouse.up()
            with page.expect_response("**/edit/remove-bg", timeout=60000) as result:
                page.click("#remove-bg")
            assert result.value.ok
            page.locator("#background-options").wait_for(state="visible", timeout=5000)
            page.click("[aria-label=Lavender]")
            if "--screens" in sys.argv:
                page.screenshot(path="instance/cutout-1440.png", animations="disabled")
            browser.close()
            print("Browser findings:", sorted(errors))
            if errors:
                raise SystemExit(1)
        finally:
            server.shutdown()
            server.server_close()
            with app.app_context():
                db.engine.dispose()


if __name__ == "__main__":
    preview()
