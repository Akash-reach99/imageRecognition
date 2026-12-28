"""Optional live test of private upload, anonymous denial, recovery and cleanup."""


def main():
    import re
    import tempfile
    from io import BytesIO
    from pathlib import Path

    import requests
    from PIL import Image

    from app.services import cloudinary_helper

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "sample.png"
        Image.new("RGB", (200, 200), (100, 150, 200)).save(path)
        url = cloudinary_helper.upload_image(str(path), folder="tests")
        if not url:
            raise SystemExit("Upload failed")
        try:
            if not cloudinary_helper.is_cloudinary_url(url) or "/image/authenticated/" not in url:
                raise SystemExit("Expected an authenticated test image.")
            unsigned = re.sub(r"/s--[A-Za-z0-9_-]+--/", "/", url, count=1)
            try:
                response = requests.get(unsigned, allow_redirects=False, timeout=15)
            except requests.RequestException:
                raise SystemExit("Could not verify anonymous access.") from None
            if response.status_code not in (401, 403, 404):
                raise SystemExit("Could not confirm that anonymous access is denied.")
            path.unlink()
            recovered = cloudinary_helper.fetch_image(url)
            if not recovered:
                raise SystemExit("Private download failed.")
            with Image.open(BytesIO(recovered[0])) as image:
                if image.size != (200, 200) or image.convert("RGB").getpixel((0, 0)) != (
                    100,
                    150,
                    200,
                ):
                    raise SystemExit("Recovered image did not match the test sample.")
        finally:
            if not cloudinary_helper.delete_image(url):
                raise SystemExit("Remote cleanup failed")
        print("Private upload, anonymous denial, recovery and cleanup succeeded.")


if __name__ == "__main__":
    main()
