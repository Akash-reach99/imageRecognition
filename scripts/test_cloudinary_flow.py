"""Optional live smoke test. Uploads a synthetic image, then removes it."""


def main():
    import tempfile
    from pathlib import Path

    from PIL import Image

    from app.services import cloudinary_helper

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "sample.jpg"
        Image.new("RGB", (200, 200), (100, 150, 200)).save(path)
        url = cloudinary_helper.upload_image(str(path), folder="tests")
        if not url:
            raise SystemExit("Upload failed")
        try:
            if not cloudinary_helper.is_cloudinary_url(url):
                raise SystemExit("Unexpected image URL")
        finally:
            if not cloudinary_helper.delete_image(url):
                raise SystemExit("Remote cleanup failed")
        print("Upload and cleanup succeeded")


if __name__ == "__main__":
    main()
