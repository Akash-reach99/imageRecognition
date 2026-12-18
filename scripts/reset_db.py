"""Destructive maintenance tool. Run explicitly from the project root."""

if __name__ == "__main__":
    if input("Delete all user accounts? Type RESET to proceed: ") != "RESET":
        raise SystemExit("Cancelled")
    from app import app, db

    with app.app_context():
        db.drop_all()
        db.create_all()
