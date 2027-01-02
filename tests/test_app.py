"""Local regression tests with temporary databases and no provider calls."""

import base64
import io
import json
import os
import smtplib
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image

os.environ.pop("IMAGE_SUITE_DATABASE_URL", None)
os.environ.update(
    DATABASE_URL="sqlite://",
    SECRET_KEY="test-only",
    CLOUDINARY_CLOUD_NAME="example",
    CLOUDINARY_API_KEY="",
    CLOUDINARY_API_SECRET="",
)
import re

from app import app, db, initialize, mail
from app.history_db import get_db_connection
from app.models import PendingVerification, User, utc_now
from app.services import cloudinary_helper, vision
from app.services import stability_processor as generator

CLOUD = "https://res.cloudinary.com/example/image/upload/v1/test.png"


class AppTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = patch.dict(
            app.config,
            TESTING=True,
            DB_PATH=str(Path(temp.name) / "test.db"),
            UPLOAD_FOLDER=temp.name,
            GENERATED_FOLDER=temp.name,
            PROCESSED_FOLDER=temp.name,
        )
        config.start()
        self.addCleanup(config.stop)
        initialize()
        with app.app_context():
            self.assertEqual(str(db.engine.url), "sqlite://")
            db.session.add(User(id=1, username="tester", email="test@example.org"))
            db.session.commit()
        self.addCleanup(self.drop_tables)
        from app.security import _attempts

        _attempts.clear()
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["_csrf"] = "test-token"
        self.client.environ_base["HTTP_X_CSRF_TOKEN"] = "test-token"

    def drop_tables(self):
        with app.app_context():
            db.drop_all()
            db.session.remove()
            db.engine.dispose()

    def sign_in(self):
        with self.client.session_transaction() as session:
            session["_user_id"] = "1"
            session["_fresh"] = True

    def test_reports_keep_model_and_user_text_literal(self):
        from reportlab.platypus import Paragraph

        from app.routes.reports import report_text

        self.sign_in()
        sample = 'A & B <b>label</b> "blue"'
        Image.new("RGB", (40, 30)).save(Path(app.config["UPLOAD_FOLDER"]) / "sample.png")
        self.assertEqual(
            report_text(sample + "\nnext"), 'A &amp; B &lt;b&gt;label&lt;/b&gt; "blue"<br/>next'
        )
        data = {
            "gemini": {"caption": sample, "details": sample},
            "metadata": {"Camera": {"Model": sample}},
            "qa_history": [{"question": sample, "answer": sample}],
            "ocr": {"extracted_text": sample},
        }
        with closing(get_db_connection()) as conn, conn:
            record = conn.execute(
                "INSERT INTO upload_history (user_id, filename, predictions) VALUES (1, ?, ?)",
                ("sample.png", json.dumps(data)),
            ).lastrowid
        with patch("app.routes.reports.Paragraph", wraps=Paragraph) as paragraph:
            with self.client.get(f"/history/download_pdf/{record}") as response:
                self.assertEqual(response.mimetype, "application/pdf")
                self.assertTrue(response.data.startswith(b"%PDF"))
        inputs = [c.args[0] for c in paragraph.call_args_list if "label" in c.args[0]]
        self.assertEqual(len(inputs), 6)
        for value in inputs:
            self.assertIn(report_text(sample), value)

    def test_public_pages(self):
        for path in ["/", "/login", "/register", "/about"]:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_authenticated_pages(self):
        self.sign_in()
        for path in [
            "/dashboard",
            "/analyzer",
            "/generate",
            "/palette_generator",
            "/history",
            "/storage",
            "/api/storage/stats",
        ]:
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_templates(self):
        for name in app.jinja_env.list_templates():
            app.jinja_env.get_template(name)
            html = (Path(app.root_path) / "templates" / name).read_text(encoding="utf8")
            for asset in re.findall(r"""url_for\(['"]static['"],\s*filename=['"]([^'"]+)""", html):
                self.assertTrue((Path(app.static_folder) / asset).is_file(), asset)

    def test_recent_images_requires_login(self):
        self.assertEqual(self.client.get("/api/recent-images").status_code, 302)

    def test_history(self):
        self.sign_in()
        conn = get_db_connection()
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO upload_history(user_id,filename,predictions) VALUES(?,?,?)",
                    [
                        (1, CLOUD, "{}"),
                        (2, "private.png", "{}"),
                        (1, "new.png", '{"source":"generation"}'),
                    ],
                )
        finally:
            conn.close()
        recent = self.client.get("/api/recent-images")
        self.assertEqual(
            [item["url"] for item in recent.json], ["/generated/new.png", "/uploads/cloud-1"]
        )
        self.assertNotIn(CLOUD.encode(), recent.data)
        for path in ["/history", "/history/1", "/storage", "/dashboard"]:
            response = self.client.get(path)
            self.assertNotIn(CLOUD.encode(), response.data, path)
            self.assertIn(b"/uploads/cloud-1", response.data, path)
            self.assertNotIn(b"private.png", response.data)
        self.assertIn(b"/generated/new.png", self.client.get("/history/3").data)
        self.assertEqual(self.client.get("/history/2").status_code, 302)
        self.assertEqual(self.client.post("/history/delete", json={"id": 2}).status_code, 404)

    def other_client(self):
        with app.app_context():
            db.session.add(User(id=2, username="other", email="other@example.org", is_admin=True))
            db.session.commit()
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(_user_id="2", _fresh=True, _csrf="other-token")
        client.environ_base["HTTP_X_CSRF_TOKEN"] = "other-token"
        return client

    def assert_private_image(self, url, other):
        with self.client.get(url) as response:
            self.assertEqual(response.status_code, 200, url)
            self.assertTrue(response.data)
            self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(other.get(url).status_code, 404, url)
        self.assertEqual(app.test_client().get(url).status_code, 302, url)

    def test_copied_links_and_related_images(self):
        self.sign_in()
        other = self.other_client()
        images = [
            "/uploads/photo.png",
            "/generated/gen.png",
            "/uploads/source.png",
            "/processed/mask.png",
            "/processed/ocr.png",
            "/processed/plot.png",
            "/processed/boxes.png",
        ]
        for url in images:
            Image.new("RGB", (10, 10)).save(Path(app.config["UPLOAD_FOLDER"]) / url.split("/")[-1])
        info = {
            "yolo": {
                "segment": {"mask_url": images[3], "plot_url": images[5]},
                "detect": {"processed_image_url": images[6]},
            },
            "ocr": {"annotated_image_url": images[4]},
        }
        with closing(get_db_connection()) as conn, conn:
            conn.executemany(
                "INSERT INTO upload_history(user_id,filename,predictions) VALUES(?,?,?)",
                [
                    (1, "photo.png", json.dumps(info)),
                    (
                        1,
                        "gen.png",
                        json.dumps({"source": "generation", "init_image_url": images[2]}),
                    ),
                    (
                        2,
                        "other.png",
                        json.dumps({"prompt": images[3], "qa_history": [{"question": images[2]}]}),
                    ),
                ],
            )
        for url in images:
            self.assert_private_image(url, other)
        self.assertNotIn(b"photo.png", other.get("/admin").data)
        for url in [
            "/generated/photo.png",
            "/uploads/gen.png",
            "/processed/photo.png",
            "/uploads/../photo.png",
            "/uploads/sub%5Cphoto.png",
            "/uploads/photo.png:other",
        ]:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.assertEqual(other.get("/history/download_pdf/1").status_code, 302)
        with self.client.get("/history/download_pdf/2") as response:
            self.assertTrue(response.data.startswith(b"%PDF"))
        with (
            patch("app.routes.analysis.get_ai_analysis") as ai,
            patch("app.routes.editor.image_editor_processor.apply_spotlight_effect") as edit,
        ):
            for name in ["photo.png", "../photo.png", CLOUD, "cloud-1"]:
                self.assertEqual(
                    other.post("/ask", json={"filename": name, "question": "What?"}).status_code,
                    404,
                )
            self.assertEqual(
                other.post(
                    "/edit/spotlight",
                    json={"original_url": "/uploads/other.png", "mask_url": images[3]},
                ).status_code,
                404,
            )
            self.assertEqual(
                self.client.post(
                    "/edit/spotlight",
                    json={"original_url": "/uploads/other.png", "mask_url": images[3]},
                ).status_code,
                404,
            )
            ai.assert_not_called()
            edit.assert_not_called()
            edit.return_value = Image.new("RGBA", (10, 10))
            result = self.client.post(
                "/edit/spotlight", json={"original_url": images[0], "mask_url": images[3]}
            )
            self.assert_private_image(result.json["processed_image_url"], other)
            ai.return_value = "Example"
            response = self.client.post("/ask", json={"filename": "photo.png", "question": "What?"})
            self.assertEqual(response.json["answer"], "Example")

    def test_legacy_static_files_are_private(self):
        self.sign_in()
        root = Path(app.config["UPLOAD_FOLDER"])
        old = root / "static"
        for folder in ["uploads", "generated", "processed"]:
            (old / folder).mkdir(parents=True)
            (old / folder / "old.png").write_bytes(b"private")
        with closing(get_db_connection()) as conn, conn:
            conn.execute(
                "INSERT INTO upload_history(user_id,filename,predictions) VALUES(1,'old.png','{}')"
            )
        with (
            patch.object(app, "instance_path", str(root)),
            patch.object(app, "_static_folder", str(old)),
            patch.dict(app.config, UPLOAD_FOLDER=str(root / "media" / "uploads")),
        ):
            self.assert_private_image("/uploads/old.png", self.other_client())
            for url in [
                "/static/uploads/old.png",
                "/static/processed/old.png",
                "/static/generated/old.png",
                "/static/UPLOADS/old.png",
                "/static/css/../uploads/old.png",
                "/static/css/%2e%2e%5cuploads%5cold.png",
            ]:
                self.assertEqual(self.client.get(url).status_code, 404, url)
        with self.client.get("/static/js/suite.js") as response:
            self.assertEqual(response.status_code, 200)

    def test_legacy_palette_and_editor_are_private(self):
        self.sign_in()
        other = self.other_client()
        image = Image.new("RGB", (16, 16))
        image.save(Path(app.config["UPLOAD_FOLDER"]) / "temp_palette_old.png")
        with closing(get_db_connection()) as conn, conn:
            conn.execute(
                "INSERT INTO standalone_media(folder,filename,user_id) "
                "VALUES('uploads','temp_palette_old.png',1)"
            )
        self.assert_private_image("/uploads/temp_palette_old.png", other)

        stream = io.BytesIO()
        image.save(stream, "PNG")
        stream.seek(0)
        with patch("app.routes.editor.image_editor_processor.apply_filter", return_value=image):
            response = self.client.post("/edit/filter", data={"file": (stream, "example.png")})
        self.assert_private_image(response.json["processed_image_url"], other)

    def mock_image_providers(self):
        self.enterContext(
            patch.multiple(
                generator,
                CLOUDFLARE_API_TOKEN="dummy-cf",
                CLOUDFLARE_ACCOUNT_ID="a" * 32,
                POLLINATIONS_API_KEY="dummy",
            )
        )
        self.enterContext(patch.object(cloudinary_helper, "upload_image", return_value=None))
        cf = self.enterContext(patch.object(generator.requests, "post"))
        poll = self.enterContext(patch.object(generator.requests, "get"))
        sample = io.BytesIO()
        Image.new("RGB", (1024, 1024), "green").save(sample, "JPEG")
        cf.return_value.status_code = 200
        cf.return_value.json.return_value = {
            "success": True,
            "result": {"image": base64.b64encode(sample.getvalue()).decode()},
        }
        poll.return_value.status_code = 200
        poll.return_value.headers = {"Content-Type": "image/jpeg"}
        poll.return_value.content = sample.getvalue()
        return cf, poll

    def test_vercel_preview_offers_only_available_tools(self):
        self.sign_in()
        self.enterContext(patch.dict(app.config, VERCEL_PREVIEW=True))
        analyzer = self.client.get("/analyzer")
        self.assertIn(b'data-tasks="metadata"', analyzer.data)
        self.assertNotIn(b'data-tasks="ocr"', analyzer.data)
        self.assertNotIn(b'data-tasks="detection"', analyzer.data)
        edit = self.client.get("/edit")
        self.assertIn(b'id="ai-mode"', edit.data)
        self.assertIn(b'class="edit-background" hidden', edit.data)
        with patch("app.routes.analysis.analyze_with_provider") as provider:
            for task in ("ocr", "detection", "segmentation"):
                data = {"file": (self.sample_png(), "test.png"), "tasks": ["gemini_description", task]}
                self.assertEqual(self.client.post("/analyze", data=data).status_code, 503)
            provider.assert_not_called()
        for action in ("remove-bg", "blur-bg", "smart-crop", "spotlight"):
            self.assertEqual(self.client.post("/edit/" + action).status_code, 503)
        self.assertEqual(self.client.post("/edit/ai").status_code, 400)

    def test_ai_edit_sends_only_one_small_reference_and_returns_private_png(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        folder = Path(app.config["PROCESSED_FOLDER"])
        before = set(folder.iterdir())
        data = {"file": (self.sample_png((480, 320)), "personal.png"), "prompt": "  Blue sky  "}
        response = self.client.post("/edit/ai", data=data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        self.assertIn("no-store", response.headers["Cache-Control"])
        with Image.open(io.BytesIO(response.data)) as result:
            self.assertEqual(result.format, "PNG")
        cf.assert_called_once()
        self.assertTrue(cf.call_args.args[0].endswith("/@cf/black-forest-labs/flux-2-klein-4b"))
        args = cf.call_args.kwargs
        self.assertEqual(args["data"], {"prompt": "Blue sky", "width": 1024, "height": 688})
        self.assertFalse(args["allow_redirects"])
        name, content, mime = args["files"]["input_image_0"]
        self.assertEqual((name, mime), ("preview.png", "image/png"))
        with Image.open(io.BytesIO(content)) as reference:
            self.assertEqual(reference.size, (480, 320))
            self.assertEqual(reference.getpixel((1, 1)), (255, 0, 0))
        poll.assert_not_called()
        cloudinary_helper.upload_image.assert_not_called()
        self.assertEqual(set(folder.iterdir()), before)

    def test_prompt_helper_uses_selected_style_and_framing(self):
        self.sign_in()
        payload = {"idea": "A red car", "style": "cyberpunk", "aspect": "portrait"}
        with patch("app.routes.generation.get_ai_text_prompt", return_value="Red car in neon") as ai:
            response = self.client.post("/generate-prompt-idea", json=payload)
            self.assertEqual(response.json["prompt"], "Red car in neon")
            self.assertIn("cyberpunk neon", ai.call_args.args[0])
            self.assertIn("portrait frame", ai.call_args.args[0])
            for invalid in ({"aspect": "bad"}, {"style": []}, {"style": "unknown"}):
                result = self.client.post("/generate-prompt-idea", json=payload | invalid)
                self.assertEqual(result.status_code, 400)
            ai.assert_called_once()
            ai.return_value = "x" * 1201
            self.assertEqual(self.client.post("/generate-prompt-idea", json=payload).status_code, 503)

    def test_direct_edit_uses_reference_and_style_without_caption(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        with patch("app.routes.generation.generate_prompt_from_image") as describe:
            result = self.client.post("/edit/ai", data={
                "file": (self.sample_png((300, 200)), "sample.png"),
                "prompt": "Keep the fence", "style": "cyberpunk",
            })
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.mimetype, "image/png")
            prompt = cf.call_args.kwargs["data"]["prompt"]
            self.assertIn("Keep the fence", prompt)
            self.assertIn("cyan and magenta", prompt)
            self.assertIn("input_image_0", cf.call_args.kwargs["files"])
            self.assertEqual(self.client.post("/edit/ai", data={
                "file": (self.sample_png(), "test.png"), "prompt": "Blue", "style": "bad"
            }).status_code, 400)
            cf.assert_called_once()
            describe.assert_not_called()
            poll.assert_not_called()

    def test_ai_edit_rejects_invalid_inputs_before_inference(self):
        cf, _ = self.mock_image_providers()
        self.assertEqual(self.client.post("/edit/ai").status_code, 302)
        self.sign_in()
        large = self.client.post("/edit/ai", data=b"x" * (1024 * 1024 + 1))
        self.assertEqual(large.status_code, 413)
        for prompt, stream in [
            ("  ", self.sample_png()),
            ("a" * 601, self.sample_png()),
            ("Blue sky", io.BytesIO(b"broken")),
            ("Blue sky", self.sample_png((512, 320))),
        ]:
            data = {"prompt": prompt, "file": (stream, "photo.png")}
            self.assertEqual(self.client.post("/edit/ai", data=data).status_code, 400)
        cf.assert_not_called()

    def test_ai_edit_distinguishes_flagged_output_from_generic_3030(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        cf.return_value.status_code = 400
        for flagged, reason in [(True, "AiError: Your output has been flagged."), (False, "Other")]:
            cf.return_value.json.return_value = {"errors": [{"code": 3030, "message": reason + " private"}]}
            with self.assertLogs("app.services.stability_processor", level="WARNING") as logs:
                response = self.client.post("/edit/ai", data={
                    "prompt": "private", "file": (self.sample_png(), "private.png"),
                })
            self.assertEqual(response.status_code, 422)
            self.assertEqual("safety check" in response.json["error"], flagged)
            self.assertIn(f"output_flagged={flagged}", str(logs.output))
            self.assertNotIn("private", response.json["error"] + str(logs.output))
        self.assertEqual(cf.call_count, 2)
        poll.assert_not_called()

    def test_ai_edit_reports_safe_cloudflare_codes(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        for status, code, expected in [
            (400, 5004, "Cloudflare 400 / 5004"),
            (403, "5035", "paid Workers plan"),
            (429, 3040, "model is busy"),
            (429, 3036, "Daily free AI quota"),
            (400, "private", "Cloudflare 400)"),
        ]:
            cf.return_value.status_code = status
            cf.return_value.json.return_value = {"errors": [{"code": code, "message": "private prompt"}]}
            with self.assertLogs("app.services.stability_processor", level="WARNING") as logs:
                response = self.client.post("/edit/ai", data={
                    "prompt": "private prompt", "file": (self.sample_png(), "private.png"),
                })
            self.assertIn(expected, response.json["error"])
            self.assertNotIn("private", response.json["error"] + str(logs.output))
        poll.assert_not_called()

    def test_ai_edit_errors_never_send_a_photo_to_backup(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        for status, expected in [(429, 429), (401, 503), (500, 503), (200, 502), (403, 422)]:
            cf.return_value.status_code = status
            cf.return_value.json.return_value = {"success": True, "result": {"image": "YmFk"}}
            data = {"prompt": "personal prompt", "file": (self.sample_png(), "photo.png")}
            result = self.client.post("/edit/ai", data=data)
            self.assertEqual(result.status_code, expected)
            self.assertNotIn("personal prompt", result.json["error"])
            self.assertNotIn("dummy-cf", result.json["error"])
        self.assertEqual(self.client.post("/edit/ai").status_code, 429)
        poll.assert_not_called()

    def test_cloudflare_default_and_manual_sizes(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        for shape, provider, size in [
            ("square", {}, (1024, 1024)),
            ("portrait", {"model_provider": "auto"}, (768, 1024)),
            ("landscape", {"model_provider": "cloudflare_flux"}, (1024, 768)),
        ]:
            result = self.client.post(
                "/generate-image", data={"prompt": "lake", "aspect": shape, **provider}
            )
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(result.json["model_provider"], "cloudflare_flux")
            self.assertFalse(result.json["fallback_used"])
            meta = result.json["metadata"]
            self.assertEqual((meta["width"], meta["height"]), size)
            self.assertEqual(cf.call_args.kwargs["json"], {"prompt": "lake", "steps": 4})
            self.assertEqual(cf.call_args.kwargs["headers"]["Authorization"], "Bearer dummy-cf")
            self.assertFalse(cf.call_args.kwargs["allow_redirects"])
            self.assertTrue(
                cf.call_args.args[0].endswith("/ai/run/@cf/black-forest-labs/flux-1-schnell")
            )
        self.assertEqual(cf.call_count, 3)
        poll.assert_not_called()

    def test_auto_backup_is_recorded_for_text_and_photo(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        cf.return_value.status_code = 429
        text = self.client.post("/generate-image", data={"prompt": "lake"})
        self.assertEqual(poll.call_count, 1)
        cf.side_effect = generator.requests.Timeout()
        sample = io.BytesIO(poll.return_value.content)
        with patch("app.routes.generation.generate_prompt_from_image", return_value="water"):
            photo = self.client.post(
                "/generate-image-from-image", data={"init_image": (sample, "lake.jpg")}
            )
        self.assertEqual(cf.call_count, 2)
        self.assertEqual(poll.call_count, 2)
        self.assertTrue(poll.call_args.args[0].endswith("/water"))
        for call in poll.call_args_list:
            self.assertEqual(call.kwargs["params"]["model"], "flux")
        with closing(get_db_connection()) as conn:
            for result in (text, photo):
                self.assertEqual(result.status_code, 200, result.data)
                row = conn.execute(
                    "SELECT predictions FROM upload_history WHERE id=?",
                    (result.json["history_id"],),
                ).fetchone()
                for info in (result.json, json.loads(row["predictions"])):
                    self.assertEqual(info["model_provider"], "pollinations_flux")
                    self.assertTrue(info["fallback_used"])

    def test_auto_stops_on_rejections_and_manual_cloudflare_never_switches(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        for code, provider in [
            (400, "auto"),
            (403, "auto"),
            (422, "auto"),
            (429, "cloudflare_flux"),
            (503, "cloudflare_flux"),
        ]:
            cf.return_value.status_code = code
            result = self.client.post(
                "/generate-image", data={"prompt": "sky", "model_provider": provider}
            )
            self.assertGreaterEqual(result.status_code, 400)
        cf.return_value.status_code = 200
        cf.return_value.json.return_value = {"success": False, "errors": ["private refusal"]}
        result = self.client.post("/generate-image", data={"prompt": "sky"})
        self.assertEqual(result.status_code, 502)
        self.assertNotIn(b"private refusal", result.data)
        poll.assert_not_called()

    def test_auto_without_cloudflare_uses_configured_backup_once(self):
        self.sign_in()
        cf, poll = self.mock_image_providers()
        poll.return_value.status_code = 402
        with patch.object(generator, "CLOUDFLARE_API_TOKEN", ""):
            result = self.client.post("/generate-image", data={"prompt": "sky"})
        self.assertEqual(result.status_code, 402)
        cf.assert_not_called()
        poll.assert_called_once()

    def test_generator_model_size_metadata_and_local_tags(self):
        self.sign_in()
        content = io.BytesIO()
        Image.new("RGB", (12, 16)).save(content, "PNG")
        with (
            patch("app.services.stability_processor.POLLINATIONS_API_KEY", "dummy"),
            patch("app.services.stability_processor.requests.get") as call,
            patch("app.services.stability_processor.requests.post") as cloudflare,
            patch.object(cloudinary_helper, "upload_image", return_value=None),
            patch("app.routes.generation.groq_processor.generate_image_tags") as tagger,
            patch("app.routes.generation.gemini_processor.generate_image_tags") as backup,
        ):
            call.return_value.status_code = 200
            call.return_value.content = content.getvalue()
            call.return_value.headers = {"Content-Type": "image/png"}
            result = self.client.post(
                "/generate-image",
                data={
                    "prompt": "  lake / cafe  ",
                    "aspect": "portrait",
                    "style": "cinematic",
                    "model_provider": "pollinations_flux",
                },
            )
            cloudflare.assert_not_called()
            self.assertEqual(result.status_code, 200, result.data)
            self.assertFalse(result.json["fallback_used"])
            self.assertTrue(result.json["image_url"].endswith(".png"))
            self.assertEqual(result.json["metadata"]["width"], 12)
            params = call.call_args.kwargs["params"]
            self.assertEqual(
                (params["width"], params["height"], params["model"]), (768, 1024, "flux")
            )
            self.assertIn("%2F", call.call_args.args[0])
            self.assertEqual(call.call_args.args[0].count("cinematic"), 1)
            self.assertEqual(call.call_args.kwargs["headers"]["Authorization"], "Bearer dummy")
            self.assertEqual(call.call_count, 1)
            tagger.assert_not_called()
            backup.assert_not_called()
            with closing(get_db_connection()) as conn:
                row = conn.execute(
                    "SELECT predictions FROM upload_history WHERE id=?",
                    (result.json["history_id"],),
                ).fetchone()
                self.assertEqual(json.loads(row["predictions"])["aspect"], "portrait")

    def test_generation_rejects_invalid_choices_before_request(self):
        self.sign_in()
        with patch("app.routes.generation.generate_image_from_prompt") as call:
            for values in [
                {"prompt": " "},
                {"prompt": "a" * 1201},
                {"aspect": "huge"},
                {"style": "weird"},
                {"model_provider": "unknown"},
            ]:
                response = self.client.post("/generate-image", data={"prompt": "lake", **values})
                self.assertEqual(response.status_code, 400)
            call.assert_not_called()

    def test_selected_model_failure_is_single_request(self):
        self.sign_in()
        with (
            patch("app.services.stability_processor.POLLINATIONS_API_KEY", "dummy"),
            patch("app.services.stability_processor.requests.get") as call,
            patch("app.services.stability_processor.requests.post") as cloudflare,
        ):
            for code in (402, 429, 503):
                call.reset_mock()
                call.return_value.status_code = code
                call.return_value.text = "private provider error"
                result = self.client.post(
                    "/generate-image",
                    data={
                        "prompt": "sky",
                        "model_provider": "pollinations_turbo",
                        "aspect": "landscape",
                    },
                )
                self.assertEqual(result.status_code, 502 if code == 503 else code)
                self.assertNotIn(b"private provider error", result.data)
                self.assertEqual(call.call_count, 1)
                cloudflare.assert_not_called()
                options = call.call_args.kwargs["params"]
                self.assertEqual(
                    (options["model"], options["width"], options["height"]),
                    ("z-image-turbo", 1024, 768),
                )

    def test_references_with_same_name_do_not_reuse_unrelated_description(self):
        self.sign_in()
        with (
            patch(
                "app.routes.generation.generate_prompt_from_image", return_value="example"
            ) as describe,
            patch(
                "app.routes.generation.generate_image_from_prompt",
                side_effect=RuntimeError("upstream secret"),
            ) as render,
        ):
            for color in ("blue", "blue", "red"):
                stream = io.BytesIO()
                Image.new("RGB", (12, 12), color).save(stream, "PNG")
                stream.seek(0)
                response = self.client.post(
                    "/generate-image-from-image",
                    data={"init_image": (stream, "photo.png"), "regenerate": "true", "style": "anime"},
                )
                self.assertEqual(response.status_code, 500)
                self.assertNotIn(b"upstream secret", response.data)
            self.assertEqual(describe.call_count, 2)
            for call in render.call_args_list:
                self.assertRegex(call.args[0], r"anime illustration.*example$")
            self.assertFalse(list(Path(app.config["UPLOAD_FOLDER"]).glob("img2img_src*")))

    def test_generated_results_and_reference_are_private(self):
        self.sign_in()
        other = self.other_client()
        stream = io.BytesIO()
        sample = Image.new("RGB", (16, 16))
        sample.save(stream, "PNG")
        stream.seek(0)
        for name in ("text.png", "image.png"):
            sample.save(Path(app.config["GENERATED_FOLDER"]) / name)
        with (
            patch(
                "app.routes.generation.generate_image_from_prompt",
                side_effect=[("text.png", "cloudflare_flux"), ("image.png", "cloudflare_flux")],
            ),
            patch("app.routes.generation.generate_prompt_from_image", return_value="example"),
            patch("app.routes.generation.groq_processor.is_available", return_value=False),
            patch(
                "app.routes.generation.gemini_processor.generate_image_tags",
                return_value=["sample"],
            ),
            patch.object(
                cloudinary_helper,
                "upload_image",
                return_value=CLOUD.replace("/upload/", "/authenticated/"),
            ),
        ):
            text_result = self.client.post("/generate-image", data={"prompt": "example"})
            image_result = self.client.post(
                "/generate-image-from-image", data={"init_image": (stream, "ref.png")}
            )
        for result in (text_result, image_result):
            self.assertEqual(result.status_code, 200, result.data)
            self.assertNotIn(b"cloudinary", result.data)
        for link in [
            text_result.json["image_url"],
            image_result.json["original_image_url"],
            image_result.json["generated_image_url"],
        ]:
            self.assert_private_image(link, other)
        with closing(get_db_connection()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM cloud_assets").fetchone()[0], 2)

    def test_private_cloud_delivery_and_deletion(self):
        self.sign_in()
        other = self.other_client()
        url = CLOUD.replace("/upload/", "/authenticated/s--abcdefgh--/")
        stream = io.BytesIO()
        Image.new("RGB", (16, 16)).save(stream, "PNG")
        stream.seek(0)
        with (
            patch.object(cloudinary_helper, "_configured", True),
            patch("app.services.cloudinary_helper.cloudinary", create=True) as sdk,
            patch("app.services.cloudinary_helper.requests.get") as fetch,
        ):
            sdk.uploader.upload.return_value = {"secure_url": url}
            response = self.client.post(
                "/analyze", data={"tasks": "metadata", "file": (stream, "example.png")}
            )
            self.assertEqual(sdk.uploader.upload.call_args.kwargs["type"], "authenticated")
            self.assertNotIn(b"cloudinary", response.data)
            link = response.json["original_image_url"]
            self.assert_private_image(link, other)
            local = Path(app.config["UPLOAD_FOLDER"]) / response.json["filename"]
            local.unlink()
            self.assertEqual(other.get(link).status_code, 404)
            fetch.assert_not_called()
            sdk.utils.private_download_url.return_value = "https://example.org/signed"
            fetch.return_value.status_code = 200
            fetch.return_value.headers = {"Content-Type": "image/png"}
            fetch.return_value.content = b"private bytes"
            self.assert_private_image(link, other)
            self.assertEqual(fetch.call_args.args[0], "https://example.org/signed")
            self.assertFalse(fetch.call_args.kwargs["allow_redirects"])
            self.assertEqual(
                sdk.utils.private_download_url.call_args.kwargs["type"], "authenticated"
            )
            self.assertNotIn(url.encode(), self.client.get("/history").data)
            sdk.uploader.destroy.return_value = {"result": "ok"}
            self.assertEqual(self.client.post("/history/delete", json={"id": 1}).status_code, 200)
            sdk.uploader.destroy.assert_called_once_with(
                "test", resource_type="image", type="authenticated"
            )
            self.assertEqual(self.client.get(link).status_code, 404)
            with closing(get_db_connection()) as conn, conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM cloud_assets").fetchone()[0], 0)
                conn.execute(
                    "INSERT INTO upload_history(user_id,filename,predictions) VALUES(1,?,'{}')",
                    (CLOUD,),
                )
            self.assert_private_image("/uploads/cloud-2", other)
            self.assertEqual(fetch.call_args.args[0], CLOUD)

    def hosted_media(self):
        """Use disposable tables and a fake private store. No Cloudinary requests."""
        self.sign_in()
        self.enterContext(patch.dict(app.config, REQUIRE_CLOUD_MEDIA=True))
        self.enterContext(patch.object(cloudinary_helper, "is_enabled", return_value=True))
        with closing(get_db_connection()) as conn, conn:
            conn.execute("ALTER TABLE standalone_media ADD COLUMN cloud_url TEXT")
            conn.execute(
                "CREATE TABLE history_media (folder TEXT, filename TEXT, url TEXT, "
                "image_id INTEGER REFERENCES upload_history(id) ON DELETE CASCADE, "
                "PRIMARY KEY(folder,filename))"
            )
        store = {}

        def upload(path, folder):
            url = CLOUD.replace("/upload/", "/authenticated/").replace(
                "test.png", f"{folder}/{Path(path).name}"
            )
            store[url] = (Path(path).read_bytes(), "image/png")
            return url

        self.enterContext(patch.object(cloudinary_helper, "upload_image", side_effect=upload))
        self.enterContext(patch.object(cloudinary_helper, "fetch_image", side_effect=store.get))
        self.enterContext(
            patch.object(
                cloudinary_helper, "delete_image", side_effect=lambda key: bool(store.pop(key))
            )
        )
        return store

    @staticmethod
    def sample_png(size=(48, 24)):
        stream = io.BytesIO()
        Image.new("RGB", size, "red").save(stream, "PNG")
        stream.seek(0)
        return stream

    def test_hosted_generation_restores_reference_export_and_deletes_both(self):
        store = self.hosted_media()
        other = self.other_client()
        output = Path(app.config["GENERATED_FOLDER"]) / "generated.png"
        output.write_bytes(self.sample_png().read())
        with (
            patch("app.routes.generation.generate_prompt_from_image", return_value="red"),
            patch(
                "app.routes.generation.generate_image_from_prompt",
                return_value=(output.name, "cloudflare_flux"),
            ),
        ):
            response = self.client.post(
                "/generate-image-from-image", data={"init_image": (self.sample_png(), "test.png")}
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(store), 2)
        self.assertFalse(output.exists())
        self.assertNotIn(b"cloudinary", response.data)
        for key in ("generated_image_url", "original_image_url"):
            link = response.json[key]
            self.assertFalse((output.parent / Path(link).name).exists())
            self.assert_private_image(link, other)
        self.assertNotIn(b"cloudinary", self.client.get("/history").data)
        self.assertEqual(self.client.get("/history/download_pdf/1").mimetype, "application/pdf")
        self.assertGreater(self.client.get("/api/storage/stats").json["total_images"], 0)
        self.assertEqual(other.post("/history/delete", json={"id": 1}).status_code, 404)
        self.assertEqual(len(store), 2)
        with patch.object(cloudinary_helper, "delete_image", return_value=False):
            with self.assertLogs(app.logger, level="ERROR"):
                self.assertEqual(
                    self.client.post("/history/delete", json={"id": 1}).status_code, 500
                )
        self.assert_private_image(response.json["original_image_url"], other)
        self.assertEqual(self.client.post("/history/delete", json={"id": 1}).status_code, 200)
        self.assertFalse(store)
        self.assertEqual(self.client.get(response.json["original_image_url"]).status_code, 404)

    def test_hosted_detection_and_editor_recover_without_disk(self):
        store = self.hosted_media()
        other = self.other_client()
        with patch("app.routes.analysis.vision.predict") as predict:
            result = predict.return_value[0]
            result.boxes = []
            result.plot.side_effect = lambda save, filename: Path(filename).write_bytes(
                self.sample_png().read()
            )
            response = self.client.post(
                "/analyze", data={"tasks": "detection", "file": (self.sample_png(), "test.png")}
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(store), 2)
        link = response.json["results"]["yolo"]["detection"]["processed_image_url"]
        self.assertFalse((Path(app.config["PROCESSED_FOLDER"]) / Path(link).name).exists())
        self.assert_private_image(link, other)
        with patch(
            "app.routes.editor.image_editor_processor.apply_remove_background",
            return_value=Image.new("RGBA", (6, 6)),
        ):
            edit = self.client.post("/edit/remove-bg", data={"file": (self.sample_png(), "a.png")})
        self.assertEqual(edit.status_code, 200, edit.data)
        self.assertFalse((Path(app.config["PROCESSED_FOLDER"]) / edit.json["filename"]).exists())
        self.assert_private_image(edit.json["processed_image_url"], other)
        self.assertEqual(len(store), 3)
        self.assertEqual(self.client.post("/history/delete", json={"id": 1}).status_code, 200)
        self.assertEqual(len(store), 1)
        self.assertEqual(other.post("/admin/delete_user/1").status_code, 302)
        self.assertFalse(store)

    def test_hosted_upload_failure_rolls_back_partial_batch(self):
        from app.services.media import MediaStorageError, save_history_media

        self.hosted_media()
        url = CLOUD.replace("/upload/", "/authenticated/")
        info = {"yolo": {"segmentation": {"mask_url": "/processed/mask.png"}}}
        with (
            app.test_request_context(),
            patch.object(cloudinary_helper, "upload_image", side_effect=[url, None]),
            patch.object(cloudinary_helper, "delete_image", return_value=True) as delete,
        ):
            with self.assertRaises(MediaStorageError):
                save_history_media("uploads", "image.png", info, [])
            delete.assert_called_once_with(url)
        with closing(get_db_connection()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0], 0)

    def test_hosted_no_silent_fallback_or_ai_charge_when_unconfigured(self):
        self.hosted_media()
        with (
            patch.object(cloudinary_helper, "is_enabled", return_value=False),
            patch("app.routes.generation.generate_image_from_prompt") as generate,
        ):
            response = self.client.post("/generate-image", data={"prompt": "test"})
            self.assertEqual(response.status_code, 503)
            self.assertIn("storage", response.json["error"])
            generate.assert_not_called()
        with patch.object(cloudinary_helper, "upload_image", return_value=None):
            response = self.client.post(
                "/analyze", data={"tasks": "metadata", "file": (self.sample_png(), "test.png")}
            )
        self.assertEqual(response.status_code, 503)
        self.assertFalse(list(Path(app.config["UPLOAD_FOLDER"]).glob("*.png")))

    def test_hosted_database_failure_discards_upload_and_temp_file(self):
        store = self.hosted_media()
        with patch("app.services.media.save_cloud_link", side_effect=RuntimeError("db failure")):
            response = self.client.post(
                "/analyze", data={"tasks": "metadata", "file": (self.sample_png(), "test.png")}
            )
        self.assertEqual(response.status_code, 500)
        self.assertFalse(store)
        self.assertFalse(list(Path(app.config["UPLOAD_FOLDER"]).glob("*.png")))
        with closing(get_db_connection()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0], 0)

    def scan_volume(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for kind in ("uploads", "processed"):
            (root / kind).mkdir()
        self.enterContext(patch.dict(app.config, OCR_STORAGE_DIR=str(root)))
        return root

    def test_hosted_ocr_keeps_original_and_annotation_off_cloudinary(self):
        store = self.hosted_media()
        root = self.scan_volume()
        other = self.other_client()
        word = {"text": "Test", "box": [16, 15, 90, 42]}
        scan = {"size": [120, 60], "lines": [{**word, "words": [word]}], "elapsed_ms": 5}
        with patch("app.routes.analysis.vision.predict") as predict:
            result = predict.return_value[0]
            result.boxes = []
            result.plot.side_effect = lambda save, filename: Path(filename).write_bytes(
                self.sample_png().read()
            )
            response = self.post_ocr(scan, ["ocr", "metadata", "detection"])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(store)
        links = [
            response.json["original_image_url"],
            response.json["results"]["ocr"]["annotated_image_url"],
            response.json["results"]["yolo"]["detection"]["processed_image_url"],
        ]
        for link in links:
            self.assertTrue((root / link.lstrip("/")).is_file())
            self.assertFalse((Path(app.config["UPLOAD_FOLDER"]) / Path(link).name).exists())
            self.assert_private_image(link, other)
        self.assertEqual(other.post("/history/delete", json={"id": 1}).status_code, 404)
        self.assertEqual(self.client.post("/history/delete", json={"id": 1}).status_code, 200)
        for link in links:
            self.assertFalse((root / link.lstrip("/")).exists())
            self.assertEqual(self.client.get(link).status_code, 404)

    def test_hosted_ocr_without_disk_stops_before_processing(self):
        store = self.hosted_media()
        scan = {"size": [120, 60], "lines": [], "elapsed_ms": 5}
        with patch("app.routes.analysis.analyze_with_provider") as provider:
            response = self.post_ocr(scan, ["ocr", "gemini_description"])
            self.assertEqual(response.status_code, 503)
            provider.assert_not_called()
        self.assertFalse(store)
        self.assertFalse(list(Path(app.config["UPLOAD_FOLDER"]).glob("*.png")))
        with closing(get_db_connection()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0], 0)

    def test_hosted_ocr_missing_volume_preserves_history_until_reconnected(self):
        self.hosted_media()
        root = self.scan_volume()
        response = self.post_ocr({"size": [120, 60], "lines": [], "elapsed_ms": 5})
        self.assertEqual(response.status_code, 200)
        link = response.json["original_image_url"]
        with patch.dict(app.config, OCR_STORAGE_DIR=str(root / "offline")):
            self.assertEqual(self.client.post("/history/delete", json={"id": 1}).status_code, 503)
        with self.client.get(link) as restored:
            self.assertEqual(restored.status_code, 200)
        self.assertEqual(self.client.post("/history/delete", json={"id": 1}).status_code, 200)
        self.assertFalse(list(root.glob("*/*")))

    def test_hosted_ocr_rolls_back_disk_and_database_failures(self):
        store = self.hosted_media()
        root = self.scan_volume()
        word = {"text": "Test", "box": [16, 15, 90, 42]}
        scan = {"size": [120, 60], "lines": [{**word, "words": [word]}], "elapsed_ms": 5}
        with patch("app.services.media.copyfileobj", side_effect=OSError("disk full")):
            self.assertEqual(self.post_ocr(scan).status_code, 503)
        with patch("app.services.media.save_cloud_link", side_effect=RuntimeError("db failure")):
            self.assertEqual(self.post_ocr(scan).status_code, 500)
        self.assertFalse(store)
        self.assertFalse(list(root.glob("*/*")))
        self.assertFalse(list(Path(app.config["UPLOAD_FOLDER"]).glob("*.png")))
        self.assertFalse(list(Path(app.config["PROCESSED_FOLDER"]).glob("*.jpg")))
        with closing(get_db_connection()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0], 0)

    def test_private_smoke_test_uses_unsigned_url_and_always_cleans_up(self):
        from scripts.test_cloudinary_flow import main

        sample = io.BytesIO()
        Image.new("RGB", (200, 200), (100, 150, 200)).save(sample, "PNG")
        url = CLOUD.replace("/upload/", "/authenticated/s--abcdefgh--/")
        with (
            patch.object(cloudinary_helper, "upload_image", return_value=url),
            patch.object(
                cloudinary_helper, "fetch_image", return_value=(sample.getvalue(), "image/png")
            ),
            patch.object(cloudinary_helper, "delete_image", return_value=True) as delete,
            patch("requests.get") as fetch,
        ):
            fetch.return_value.status_code = 401
            main()
            self.assertEqual(fetch.call_args.args[0], url.replace("s--abcdefgh--/", ""))
            delete.assert_called_once_with(url)
            delete.reset_mock()
            fetch.return_value.status_code = 200
            with self.assertRaises(SystemExit):
                main()
            delete.assert_called_once_with(url)

    def test_remote_host(self):
        self.assertTrue(cloudinary_helper.is_cloudinary_url(CLOUD))
        self.assertFalse(
            cloudinary_helper.is_cloudinary_url(CLOUD.replace(".com/", ".com.example/"))
        )
        self.assertFalse(cloudinary_helper.is_cloudinary_url(CLOUD.replace("example", "other")))

    def test_palette(self):
        self.sign_in()
        data = io.BytesIO()
        image = Image.new("RGB", (32, 32))
        image.putdata([(i % 256, i // 4, 100) for i in range(1024)])
        image.save(data, "PNG")
        data.seek(0)
        result = self.client.post("/palette", data={"file": (data, "colors.png")})
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json["palette"])
        self.assertEqual(
            self.client.post("/palette", data={"file": (io.BytesIO(b"x"), "bad.txt")}).status_code,
            400,
        )

    def test_palette_refinement_keeps_no_media(self):
        self.sign_in()
        folder = Path(app.config["UPLOAD_FOLDER"])
        existing = folder / "temp_palette_old.png"
        existing.write_bytes(b"unchanged")
        before = set(folder.iterdir())
        upload = self.enterContext(patch.object(cloudinary_helper, "upload_image"))
        for hosted in (False, True):
            with self.subTest(hosted=hosted), patch.dict(app.config, REQUIRE_CLOUD_MEDIA=hosted):
                for size in [(1, 1), (2, 3), (600, 1), (32, 32)]:
                    data = {"file": (self.sample_png(size), "test.png")}
                    result = self.client.post("/palette", data=data)
                    self.assertEqual(result.status_code, 200)
                    self.assertEqual(set(result.json), {"palette"})
                    self.assertTrue(result.json["palette"])
                with patch("app.images.cv2.imdecode", return_value=None):
                    data = {"file": (self.sample_png(), "fail.png")}
                    self.assertEqual(self.client.post("/palette", data=data).status_code, 422)
                self.assertEqual(set(folder.iterdir()), before)
                self.assertEqual(existing.read_bytes(), b"unchanged")
                with closing(get_db_connection()) as conn:
                    for table in ("standalone_media", "upload_history"):
                        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                        self.assertEqual(count, 0)
        upload.assert_not_called()

    def test_model_reuse(self):
        from unittest.mock import MagicMock

        module = MagicMock()
        with patch.dict("sys.modules", ultralytics=module), patch.dict(vision._models, clear=True):
            for _ in range(2):
                vision.predict("detection", "sample.jpg")
            module.YOLO.assert_called_once()

    def test_registration(self):
        with patch.object(mail, "send") as send:
            self.client.post(
                "/register",
                data={
                    "username": "newuser",
                    "email": "new@example.org",
                    "password": "example-password",
                },
            )
        code = re.search(r"\b\d{6}\b", send.call_args.args[0].body).group()
        with self.client.session_transaction() as session:
            self.assertNotIn("register_data", session)
            self.assertIn("register_token", session)
            self.assertNotIn("pw_hash", str(dict(session)))
        self.client.post("/verify_registration", data={"otp": "000000"})
        with app.app_context():
            self.assertEqual(User.query.count(), 1)
        result = self.client.post("/verify_registration", data={"otp": code})
        self.assertTrue(result.location.endswith("/login"))
        with app.app_context():
            self.assertEqual(User.query.count(), 2)

    def test_delete(self):
        self.sign_in()
        conn = get_db_connection()
        with conn:
            conn.execute(
                "INSERT INTO upload_history(user_id,filename,predictions) VALUES(1,?,?)",
                (CLOUD, "{}"),
            )
        conn.close()
        with patch.object(cloudinary_helper, "delete_image", return_value=True) as remove:
            self.assertEqual(
                self.client.post("/delete_history_bulk", json={"ids": None}).status_code, 400
            )
            remove.assert_not_called()
            self.assertEqual(self.client.post("/history/delete", json={"id": 1}).json["deleted"], 1)
            remove.assert_called_once_with(CLOUD)

    def test_corrupt_upload_stays_local(self):
        self.sign_in()
        with patch.object(cloudinary_helper, "upload_image") as upload:
            response = self.client.post(
                "/analyze",
                data={"tasks": "metadata", "file": (io.BytesIO(b"corrupt"), "photo.jpg")},
            )
            self.assertEqual(response.status_code, 400)
            upload.assert_not_called()

    def test_local_analysis(self):
        self.sign_in()
        stream = io.BytesIO()
        Image.new("RGB", (32, 32)).save(stream, "PNG")
        stream.seek(0)
        with patch.object(cloudinary_helper, "upload_image", return_value=None):
            response = self.client.post(
                "/analyze", data={"tasks": "metadata", "file": (stream, "sample.png")}
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["metadata"]["width"], 32)
        self.assertTrue(response.json["original_image_url"].startswith("/uploads/"))

    def test_editor_upload(self):
        self.sign_in()
        self.assertEqual(self.client.get("/edit").status_code, 200)
        stream = io.BytesIO()
        image = Image.new("RGBA", (8, 8))
        image.save(stream, "PNG")
        stream.seek(0)
        with patch(
            "app.routes.editor.image_editor_processor.apply_remove_background", return_value=image
        ):
            response = self.client.post("/edit/remove-bg", data={"file": (stream, "photo.png")})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["filename"].endswith(".png"))
        self.assertTrue(
            (Path(app.config["PROCESSED_FOLDER"]) / response.json["filename"]).is_file()
        )

    def test_bulk_actions_protect_admin(self):
        self.sign_in()
        toggle = "/admin/bulk_toggle_admin"
        delete = "/admin/bulk_delete"
        for endpoint in (toggle, delete):
            self.assertEqual(self.client.post(endpoint, json={"user_ids": [1]}).status_code, 403)
        with app.app_context():
            db.session.get(User, 1).is_admin = True
            db.session.add(User(id=2, username="other", email="other@example.org"))
            db.session.commit()
        for endpoint in (toggle, delete):
            for ids in (["1"], [True], [1], "1", [2, "1"]):
                result = self.client.post(endpoint, json={"user_ids": ids})
                self.assertEqual(result.status_code, 400)
        selection = {"user_ids": [1, 2, 2]}
        self.assertEqual(self.client.post(toggle, json=selection).json["toggled"], 1)
        self.assertEqual(self.client.post(delete, json=selection).json["deleted"], 1)
        with app.app_context():
            self.assertTrue(db.session.get(User, 1).is_admin)
            self.assertIsNone(db.session.get(User, 2))

    def test_admin_activity(self):
        self.sign_in()
        with app.app_context():
            db.session.get(User, 1).is_admin = True
            db.session.commit()
        conn = get_db_connection()
        with conn:
            conn.execute(
                "INSERT INTO upload_history(user_id,filename,predictions) VALUES (1,?,?)",
                ("demo.png", '{"source":"generation"}'),
            )
        conn.close()
        response = self.client.get("/admin")
        self.assertIn(b"/generated/demo.png", response.data)
        self.assertIn(b"generated an image", response.data)

    def post_ocr(self, payload, tasks="ocr"):
        stream = io.BytesIO()
        Image.new("RGB", (120, 60), "white").save(stream, "PNG")
        stream.seek(0)
        data = {"tasks": tasks, "file": (stream, "test.png")}
        if payload is not None:
            data["local_ocr"] = json.dumps(payload)
        return self.client.post("/analyze", data=data)

    def test_local_ocr_preserves_private_boxes_and_history_without_ai(self):
        self.sign_in()
        other = self.other_client()
        word = {"text": "Test", "box": [16, 15, 90, 42]}
        scan = {
            "size": [120, 60],
            "elapsed_ms": 1536,
            "lines": [{**word, "words": [word]}],
            "retried": True,
            "noisy": True,
            "provider": "gemini",
        }
        with (
            patch("app.routes.analysis.analyze_with_provider") as provider,
            patch("app.routes.analysis.get_imagga_tags") as tags,
            patch.object(cloudinary_helper, "upload_image") as upload,
        ):
            response = self.post_ocr(scan, ["ocr", "metadata"])
            provider.assert_not_called()
            tags.assert_not_called()
            upload.assert_not_called()
        self.assertEqual(response.status_code, 200, response.data)
        ocr = response.json["results"]["ocr"]
        self.assertEqual(ocr["provider"], "Tesseract.js")
        self.assertEqual(ocr["extracted_text"], "Test")
        self.assertEqual(ocr["lines"], scan["lines"])
        self.assertTrue(ocr["retried"])
        self.assertEqual(ocr["time_taken"], 1.54)
        self.assert_private_image(ocr["annotated_image_url"], other)
        with closing(get_db_connection()) as conn:
            row = conn.execute(
                "SELECT predictions FROM upload_history WHERE filename=?",
                (response.json["filename"],),
            ).fetchone()
            self.assertEqual(json.loads(row["predictions"])["ocr"], ocr)
        path = Path(app.config["PROCESSED_FOLDER"]) / Path(ocr["annotated_image_url"]).name
        with Image.open(path) as annotated:
            self.assertEqual(annotated.size, (120, 60))
            self.assertLess(annotated.getpixel((30, 14))[0], 205)
            # The label sits above the line, leaving the original text unobscured.
            self.assertLess(annotated.getpixel((17, 8))[0], 150)
            self.assertGreater(annotated.getpixel((30, 28))[0], 235)

    def test_empty_and_invalid_ocr_never_activate_ai(self):
        self.sign_in()
        scan = {"size": [120, 60], "lines": [], "elapsed_ms": 500}
        line = {"text": "hi", "box": [1, 2, 6, 8], "words": []}
        with (
            patch("app.routes.analysis.analyze_with_provider") as provider,
            patch.object(cloudinary_helper, "upload_image") as upload,
        ):
            for payload in [
                None,
                [],
                {},
                {**scan, "size": [60, 120]},
                {**scan, "lines": [1]},
                {**scan, "lines": [{**line, "box": [0, 0, 900, 100]}]},
                {**scan, "lines": [{**line, "words": [{"text": "hi", "box": [-1, 0, 2, 3]}]}]},
            ]:
                self.assertEqual(self.post_ocr(payload).status_code, 400)
            result = self.post_ocr(scan)
            provider.assert_not_called()
            upload.assert_not_called()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["results"]["ocr"]["detection_count"], 0)
        self.assertNotIn("annotated_image_url", result.json["results"]["ocr"])

    def _request_otp(self):
        with patch.object(mail, "send") as send:
            response = self.client.post(
                "/login", data={"login_type": "otp", "email_otp": "test@example.org"}
            )
        self.assertEqual(response.location, "/verify_otp")
        return re.search(r"\b\d{6}\b", send.call_args.args[0].body).group()

    def test_demo_and_login_destination(self):
        page = self.client.get("/")
        self.assertIn(b"/login?next=/analyzer", page.data)
        for filename in ("alpine-drive.jpg", "tool-scenes.jpg"):
            with self.client.get("/static/showcase/" + filename) as image:
                self.assertEqual(image.status_code, 200)
                self.assertEqual(image.mimetype, "image/jpeg")
        self.assertEqual(self.client.get("/static/showcase/private.jpg").status_code, 404)
        with patch.object(mail, "send") as send:
            response = self.client.post(
                "/login?next=/analyzer", data={"login_type": "otp", "email_otp": "test@example.org"}
            )
        self.assertEqual(response.location, "/verify_otp?next=/analyzer")
        code = re.search(r"\b\d{6}\b", send.call_args.args[0].body).group()
        self.assertIn(
            b'action="/verify_otp?next=/analyzer"', self.client.get(response.location).data
        )
        self.assertEqual(
            self.client.post(response.location, data={"otp": code}).location, "/analyzer"
        )

    def test_password_and_logout(self):
        with app.app_context():
            db.session.get(User, 1).set_password("correct password")
            db.session.commit()
        login = {"login_type": "password", "username": "tester", "password": "correct password"}
        self.assertEqual(
            self.client.post("/login?next=https://example.org", data=login).location, "/dashboard"
        )
        page = self.client.get("/dashboard")
        self.assertEqual(page.status_code, 200)
        token = re.search(rb'name="_csrf" value="([^"]+)"', page.data).group(1).decode()
        self.assertNotEqual(token, "test-token")
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.client.post("/logout").status_code, 400)
        self.client.environ_base.pop("HTTP_X_CSRF_TOKEN")
        self.assertEqual(self.client.post("/logout", data={"_csrf": token}).location, "/")
        self.assertEqual(self.client.get("/dashboard").status_code, 302)
        self.assertIsNone(self.client.get_cookie("remember_token"))

    def test_csrf_login_form(self):
        client = app.test_client()
        page = client.get("/login")
        token = re.search(rb'name="_csrf" value="([^"]+)"', page.data).group(1).decode()
        with patch.object(mail, "send") as send:
            data = {"login_type": "otp", "email_otp": "test@example.org"}
            response = client.post("/login", data=data, headers={"Accept": "text/html"})
            self.assertEqual(response.status_code, 400)
            self.assertIn(b"Session expired", response.data)
            self.assertEqual(
                client.post("/login", data={**data, "_csrf": "incorrect"}).status_code, 400
            )
            send.assert_not_called()
            self.assertEqual(client.post("/login", data={**data, "_csrf": token}).status_code, 302)
            send.assert_called_once()

    def test_otp_replay_and_storage(self):
        code = self._request_otp()
        with self.client.session_transaction() as session:
            token = session["login_token"]
            self.assertNotIn("otp_user_id", session)
        with app.app_context():
            self.assertIsNone(db.session.get(User, 1).otp_secret)
            self.assertEqual(len(db.session.get(PendingVerification, token).digest), 64)
        self.assertEqual(self.client.post("/verify_otp", data={"otp": code}).location, "/dashboard")
        self.assertEqual(self.client.get("/dashboard").status_code, 200)
        other = app.test_client()
        with other.session_transaction() as session:
            session["login_token"] = token
            session["_csrf"] = "other"
        other.post("/verify_otp", data={"otp": code, "_csrf": "other"})
        self.assertEqual(other.get("/dashboard").status_code, 302)

    def test_otp_expiration(self):
        code = self._request_otp()
        with app.app_context():
            PendingVerification.query.one().expires_at = utc_now()
            db.session.commit()
        self.client.post("/verify_otp", data={"otp": code})
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_resend_replaces_old_token(self):
        self._request_otp()
        with self.client.session_transaction() as session:
            old = session["login_token"]
        self._request_otp()
        with app.app_context():
            self.assertIsNone(db.session.get(PendingVerification, old))
            self.assertEqual(PendingVerification.query.count(), 1)

    def test_otp_attempt_budget(self):
        code = self._request_otp()
        for _ in range(5):
            response = self.client.post("/verify_otp", data={"otp": "000000"})
            self.assertEqual(response.status_code, 200)
        with app.app_context():
            self.assertEqual(PendingVerification.query.count(), 0)
        self.client.post(
            "/verify_otp", data={"otp": code}, environ_overrides={"REMOTE_ADDR": "192.0.2.2"}
        )
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_auth_logs_registration_without_secrets(self):
        form = {"username": "privateperson", "email": "private@example.org", "password": "hidden!"}
        with (
            self.assertLogs("app.auth", level="INFO") as events,
            patch.object(mail, "send") as send,
            patch.object(app.extensions["mail"], "suppress", False),
        ):
            self.client.post("/register", data=form)
            code = re.search(r"\b\d{6}\b", send.call_args.args[0].body).group()
            with self.client.session_transaction() as session:
                token = session["register_token"]
            self.client.post("/verify_registration", data={"otp": code})
        output = "\n".join(events.output)
        self.assertEqual(
            re.findall(r"event=(\w+)", output),
            ["registration_requested", "code_generated", "smtp_accepted",
             "verification_pending", "code_verified", "account_created"],
        )
        self.assertEqual(len(set(re.findall(r"trace=(\w+)", output))), 2)
        for private in (*form.values(), code, token, "test-token"):
            self.assertNotIn(private, output)

    def test_auth_logs_mail_category_without_provider_reply(self):
        failure = smtplib.SMTPAuthenticationError(535, b"private@example.org sensitive text")
        with self.assertLogs("app.auth") as events, patch.object(mail, "send", side_effect=failure):
            for address in ("test@example.org", "unknown@example.org"):
                result = self.client.post("/login", data={"login_type": "otp", "email_otp": address})
                self.assertEqual(result.location, "/verify_otp")
        output = "\n".join(events.output)
        self.assertIn("mail_failed reason=authentication smtp_status=535", output)
        self.assertIn("otp_skipped_no_eligible_account", output)
        for private in ("example.org", "sensitive text", "smtp_accepted", "verification_pending"):
            self.assertNotIn(private, output)

    def test_mail_failure_and_unknown_user(self):
        with patch.object(mail, "send", side_effect=RuntimeError("mail failed")) as send:
            for email in ("test@example.org", "missing@example.org"):
                result = self.client.post("/login", data={"login_type": "otp", "email_otp": email})
                self.assertEqual(result.location, "/verify_otp")
            send.assert_called_once()
        with app.app_context():
            self.assertEqual(PendingVerification.query.count(), 0)

    def test_throttle_recovers(self):
        data = {"login_type": "password", "username": "tester"}
        with patch("app.security.monotonic", return_value=100) as clock:
            for _ in range(12):
                self.assertEqual(self.client.post("/login", data=data).status_code, 200)
            blocked = self.client.post("/login", data=data, headers={"Accept": "text/html"})
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.headers["Retry-After"], "300")
            self.assertIn(b"Too many attempts", blocked.data)
            clock.return_value = 400
            self.assertEqual(self.client.post("/login", data=data).status_code, 200)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        from app.services import ai_provider

        self.ai = ai_provider
        self.enterContext(
            patch.multiple(
                ai_provider, AI_PROVIDER="auto", GROQ_AVAILABLE=True, GEMINI_AVAILABLE=True
            )
        )

    def test_primary_succeeds(self):
        with (
            patch.object(self.ai, "get_groq_analysis", return_value="caption"),
            patch.object(self.ai, "get_gemini_analysis") as backup,
        ):
            self.assertEqual(self.ai.get_ai_analysis("test.png", "describe"), "caption")
            backup.assert_not_called()

    def test_text_fallback(self):
        with (
            patch.object(self.ai, "get_groq_text_prompt", return_value="An error occurred: 429"),
            patch.object(self.ai, "get_gemini_text_prompt", return_value="blue") as backup,
        ):
            self.assertEqual(self.ai.get_ai_text_prompt("color"), "blue")
            backup.assert_called_once_with("color")

    def test_image_prompt_fallback(self):
        with (
            patch.object(self.ai, "generate_prompt_from_image_groq", return_value=" "),
            patch.object(self.ai, "gemini_generate_prompt", return_value="sunset") as backup,
        ):
            self.assertEqual(
                self.ai.generate_prompt_from_image("a.png", "recreate", "oil"), "sunset"
            )
            backup.assert_called_once_with("a.png", "recreate", "oil")

    def test_missing_provider_and_failure(self):
        self.ai.GROQ_AVAILABLE = False
        with (
            patch.object(self.ai, "get_groq_analysis") as primary,
            patch.object(
                self.ai, "get_gemini_analysis", side_effect=RuntimeError("private details")
            ) as backup,
        ):
            self.assertEqual(self.ai.get_ai_analysis("a", "b"), self.ai.ERROR)
            primary.assert_not_called()
            backup.assert_called_once()

    def test_single_provider(self):
        self.ai.AI_PROVIDER = "groq"
        with (
            patch.object(self.ai, "get_groq_analysis", return_value="Error: unavailable"),
            patch.object(self.ai, "get_gemini_analysis") as backup,
        ):
            self.assertEqual(self.ai.get_ai_analysis("a", "b"), self.ai.ERROR)
            backup.assert_not_called()
