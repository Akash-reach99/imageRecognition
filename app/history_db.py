import json
import sqlite3

from app import app


def get_db_connection():
    conn = sqlite3.connect(app.config["DB_PATH"])
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def initialize_db():
    conn = get_db_connection()
    if conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS upload_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    predictions TEXT NOT NULL, -- Storing JSON as text
                    upload_timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS image_tags (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    image_id INTEGER NOT NULL,
                    tag_name TEXT NOT NULL,
                    source TEXT NOT NULL, -- e.g., 'YOLO', 'Gemini'
                    confidence REAL, -- Confidence score, if applicable
                    FOREIGN KEY (image_id) REFERENCES upload_history (id)
                        ON DELETE CASCADE -- Delete tags if image is deleted
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tag_name ON image_tags (tag_name);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_image_id ON image_tags (image_id);")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cloud_assets (
                    image_id INTEGER PRIMARY KEY REFERENCES upload_history(id) ON DELETE CASCADE,
                    url TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS standalone_media (
                    folder TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    PRIMARY KEY (folder, filename)
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_owner_file ON upload_history(user_id,filename)"
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_id ON upload_history (user_id);")
        conn.close()
        print("[INFO] SQLite database and tables confirmed.")


def is_generated(predictions):
    """Handle older history entries with missing or malformed result data."""
    try:
        source = json.loads(predictions).get("source")
        return isinstance(source, str) and "generation" in source
    except (ValueError, TypeError, AttributeError):
        return False
