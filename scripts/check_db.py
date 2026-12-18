import sqlite3
from pathlib import Path

if __name__ == "__main__":
    conn = sqlite3.connect(
        (Path(__file__).resolve().parents[1] / "analysis_history.db").as_uri() + "?mode=ro",
        uri=True,
    )
    conn.row_factory = sqlite3.Row
    cloud_ids = set()
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cloud_assets'"
    ).fetchone():
        cloud_ids = {row[0] for row in conn.execute("SELECT image_id FROM cloud_assets")}
    rows = conn.execute(
        "SELECT id, user_id, filename, upload_timestamp FROM upload_history ORDER BY id DESC LIMIT 10"
    ).fetchall()

    if not rows:
        print("DB is EMPTY - no history records yet. Upload an image first.")
    else:
        print(f"Found {len(rows)} records:")
        for r in rows:
            fname = r["filename"]
            if fname.startswith("https://"):
                status = "LEGACY CLOUD"
            elif r["id"] in cloud_ids:
                status = "LOCAL + CLOUD"
            else:
                status = "LOCAL"
            print(f"  ID {r['id']} | {status} | {r['upload_timestamp']}")
    conn.close()
