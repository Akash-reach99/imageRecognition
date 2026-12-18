"""Offline media audit fixtures. No Flask configuration or network needed."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from scripts.audit_storage import report, scan, summary


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "analysis_history.db"
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute(
                "CREATE TABLE upload_history(id INTEGER PRIMARY KEY,filename TEXT,predictions TEXT)"
            )

    def media(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def test_references_and_duplicate_counts(self):
        data = {
            "source": "generation-img2img",
            "init_image_url": "/uploads/ref.png",
            "yolo": {"seg": {"mask_url": "/processed/mask.png"}},
            "ocr": {"annotated_image_url": "/processed/ocr.png"},
            "prompt": "/uploads/unused.png",
        }
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO upload_history VALUES(1,'main.png',?)", (json.dumps(data),))
            conn.execute("CREATE TABLE standalone_media(folder TEXT,filename TEXT)")
            conn.execute("INSERT INTO standalone_media VALUES('processed','edit.png')")
            conn.execute("CREATE TABLE cloud_assets(image_id INTEGER,url TEXT)")
            conn.execute("INSERT INTO cloud_assets VALUES(1,'https://example.org/private')")
        self.media("static/uploads/ref.png", b"same")
        self.media("instance/media/generated/main.png", b"same")
        self.media("static/uploads/unused.png", b"same")
        self.media("static/processed/mask.png", b"diff")
        self.media("static/processed/ocr.png", b"more")
        self.media("instance/media/processed/edit.png", b"edit")
        before = self.db.read_bytes()
        files, groups, notes = scan(self.root)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual([i.path.name for i in files if not i.linked], ["unused.png"])
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            [row[1:] for row in summary(files, groups)], [(6, 24), (2, 8), (1, 4), (1, 4)]
        )
        self.assertNotIn("https://example.org", report(files, groups, notes))
        self.assertEqual(notes["History entries with cloud copies"], 1)
        self.assertEqual((self.root / "static/uploads/unused.png").read_bytes(), b"same")

    def test_legacy_history_missing_paths_and_private_report(self):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.executemany(
                "INSERT INTO upload_history(filename,predictions) VALUES(?,?)",
                [
                    ("absent.png", "bad json"),
                    (
                        "https://example.org/private",
                        json.dumps({"init_image_url": "/uploads/missing.png"}),
                    ),
                ],
            )
        self.media("static/uploads/a&b.png", b"duplicate")
        self.media("static/generated/other.png", b"duplicate")
        self.media("instance/preview.png", b"duplicate")
        files, groups, notes = scan(self.root)
        self.assertEqual(len(files), 2)
        self.assertFalse(any(i.linked_twin for i in files))
        self.assertEqual(notes["Unreadable history records"], 1)
        self.assertEqual(notes["Main image paths absent locally"], 1)
        self.assertEqual(notes["Reference or processed paths absent locally"], 1)
        html = report(files, groups, notes)
        self.assertIn("a&amp;b.png", html)
        self.assertNotIn("example.org", html)
        self.assertNotIn("bad json", html)

    def test_missing_database_never_created(self):
        with self.assertRaises(sqlite3.OperationalError):
            scan(self.root / "absent")
        self.assertFalse((self.root / "absent" / "analysis_history.db").exists())
