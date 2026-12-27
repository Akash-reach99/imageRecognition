"""Destructive maintenance tool. Run explicitly from the project root."""

if __name__ == "__main__":
    import os

    if "IMAGE_SUITE_DATABASE_URL" in os.environ:
        raise SystemExit("This reset tool is for local databases only.")
    if input("Delete all user accounts? Type RESET to proceed: ") != "RESET":
        raise SystemExit("Cancelled")
    from app import app, db

    with app.app_context():
        db.drop_all()
        db.create_all()
