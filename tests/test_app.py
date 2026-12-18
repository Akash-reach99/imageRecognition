"""Local regression tests with temporary databases and no provider calls."""

import io
import json
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image

os.environ.update(DATABASE_URL="sqlite://", SECRET_KEY="test-only", CLOUDINARY_CLOUD_NAME="example")
import re

from app import app, db, initialize, mail
from app.history_db import get_db_connection
from app.models import PendingVerification, User, utc_now
from app.services import cloudinary_helper, vision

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

    def test_palette_and_editor_are_private(self):
        self.sign_in()
        other = self.other_client()
        for endpoint, key in [("/palette", "image_url"), ("/edit/filter", "processed_image_url")]:
            stream = io.BytesIO()
            Image.new("RGB", (16, 16)).save(stream, "PNG")
            stream.seek(0)
            with patch(
                "app.routes.editor.image_editor_processor.apply_filter",
                return_value=Image.new("RGB", (16, 16)),
            ):
                response = self.client.post(endpoint, data={"file": (stream, "example.png")})
            self.assert_private_image(response.json[key], other)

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
                side_effect=["text.png", "image.png"],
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

    def test_ocr_fallback(self):
        from app.services import ai_provider as ai

        self.sign_in()
        stream = io.BytesIO()
        Image.new("RGB", (120, 60), "white").save(stream, "PNG")
        stream.seek(0)
        with (
            patch.multiple(ai, AI_PROVIDER="auto", GROQ_AVAILABLE=True, GEMINI_AVAILABLE=True),
            patch.object(ai, "get_groq_analysis", side_effect=TimeoutError) as primary,
            patch.object(
                ai,
                "get_gemini_analysis",
                return_value='{"detections":[{"text":"Test","box_2d":[100,200,500,800]}]}',
            ) as secondary,
            patch.object(cloudinary_helper, "upload_image", return_value=None),
        ):
            response = self.client.post(
                "/analyze", data={"tasks": "ocr", "file": (stream, "test.png")}
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("[x_min, y_min", primary.call_args.args[1])
        self.assertIn("[y_min, x_min", secondary.call_args.args[1])
        ocr = response.json["results"]["ocr"]
        self.assertEqual(ocr["provider"], "gemini")
        self.assertEqual(ocr["extracted_text"], "Test")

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
