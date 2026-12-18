"""Check responsive pages in Edge with temporary SQLite data and local assets."""

import logging
import os
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server


def preview():
    os.environ.update(
        DATABASE_URL="sqlite://",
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
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        app.config.update(
            TESTING=True,
            DB_PATH=str(Path(tmp) / "history.db"),
            UPLOAD_FOLDER=tmp,
            GENERATED_FOLDER=tmp,
            PROCESSED_FOLDER=tmp,
        )
        initialize()
        with app.app_context():
            assert str(db.engine.url) == "sqlite://"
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
                "INSERT INTO upload_history (user_id,filename,predictions) VALUES (1,'sample.png','{}')"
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
            page.on(
                "response",
                lambda resp: (
                    errors.add(str(resp.status) + " " + resp.url) if resp.status >= 400 else None
                ),
            )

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
            page.goto("/palette_generator")
            page.set_input_files("#file", str(Path(tmp) / "sample.png"))
            with page.expect_response("**/palette", timeout=6000) as response:
                page.click("#palette-submit-btn")
            assert len(response.value.json()["palette"]) == 10
            page.goto("/generate")
            page.locator('[data-tab="text-to-image"]').click()
            page.locator("#theme-switcher").check(force=True)
            page.goto("/dashboard")
            if "--screens" in sys.argv:
                page.screenshot(path="instance/dashboard-dark.png", animations="disabled")
            if "--layout-only" in sys.argv:
                print("Browser findings:", sorted(errors))
                if errors:
                    raise SystemExit(1)
                return
            page.goto("/edit")
            with page.expect_response("**/edit/remove-bg", timeout=60000) as result:
                page.set_input_files("#file", str(Path(tmp) / "sample.png"))
            assert result.value.ok
            page.locator("#download-edited-btn").wait_for(state="visible", timeout=5000)
            browser.close()
            print("Browser findings:", sorted(errors))
            if errors:
                raise SystemExit(1)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    preview()
