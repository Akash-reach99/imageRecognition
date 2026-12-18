import cv2
import numpy as np
from PIL import Image
from PIL.ExifTags import GPSTAGS, TAGS

from app import app


def allowed_file(filename):
    return (
        "." in filename and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]
    )


def _convert_to_degrees(value):
    """Helper to convert GPS exif data to degrees."""
    d, m, s = value
    return d + (m / 60.0) + (s / 3600.0)


def get_exif_data(image_path):
    """Extracts EXIF data, focusing on GPS."""
    exif_data = {}
    gps_info = {}
    friendly_message = None

    try:
        img = Image.open(image_path)
        info = img._getexif()

        if not info:
            friendly_message = "No EXIF data found. Image may have been scrubbed of metadata (e.g., by WhatsApp or Instagram)."
            return {"EXIF Data": {"Info": friendly_message}}

        # Standard EXIF data
        for tag, value in info.items():
            decoded_tag = TAGS.get(tag, tag)
            if decoded_tag in ["Make", "Model", "DateTime", "Software"]:
                exif_data[decoded_tag] = value

        # GPS Data
        gps_tag = 34853  # GPSInfo IFD Pointer
        if gps_tag not in info:
            friendly_message = "No location data found in this image."
        else:
            gps_data = {}
            # Use GPSTAGS, not TAGS, to decode the GPS sub-dictionary
            gps_ifd = info[gps_tag]
            for t in gps_ifd:
                sub_decoded = GPSTAGS.get(t, t)
                gps_data[sub_decoded] = gps_ifd[t]

            lat = gps_data.get("GPSLatitude")
            lat_ref = gps_data.get("GPSLatitudeRef")
            lon = gps_data.get("GPSLongitude")
            lon_ref = gps_data.get("GPSLongitudeRef")

            if lat and lat_ref and lon and lon_ref:
                lat_deg = _convert_to_degrees(lat)
                lon_deg = _convert_to_degrees(lon)

                if lat_ref in ["S", "s"]:
                    lat_deg = -lat_deg
                if lon_ref in ["W", "w"]:
                    lon_deg = -lon_deg

                gps_info = {"latitude": lat_deg, "longitude": lon_deg}
            else:
                friendly_message = "EXIF data found, but it does not contain GPS coordinates."

    except Exception as e:
        print(f"[ERROR] Could not read EXIF data: {e}")
        friendly_message = (
            "Could not read EXIF data. The file might be corrupted or in an unsupported format."
        )

    # Compile the final metadata dictionary
    metadata_output = {}
    if exif_data:
        metadata_output["Device Info"] = exif_data

    if gps_info:
        metadata_output["gps_info"] = gps_info
        metadata_output["Location"] = {"Status": "Coordinates Found!"}
    elif friendly_message:
        metadata_output["Location"] = {"Status": friendly_message}

    return metadata_output


def get_color_palette(image_path, num_colors=10, resize_dim=256):
    try:
        image = cv2.imread(image_path)
        if image is None:
            print(f"[ERROR] Palette: Failed to read image file: {image_path}")
            return []

        height, width = image.shape[:2]
        if max(height, width) > resize_dim:
            if height > width:
                scale = resize_dim / height
                new_height = resize_dim
                new_width = int(width * scale)
            else:
                scale = resize_dim / width
                new_width = resize_dim
                new_height = int(height * scale)
            image = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_AREA)
            if image is None:
                print(f"[ERROR] Palette: Failed to resize image: {image_path}")
                return []

        image_lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        pixels = image_lab.reshape((-1, 3))
        if pixels.shape[0] == 0:
            print(f"[ERROR] Palette: No pixels found after reshaping image: {image_path}")
            return []
        pixels = np.float32(pixels)

        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0)
        attempts = 10
        compactness, labels, centers_lab = cv2.kmeans(
            pixels, num_colors, None, criteria, attempts, cv2.KMEANS_PP_CENTERS
        )

        if centers_lab is None or len(centers_lab) == 0:
            print(f"[ERROR] Palette: K-Means failed to find centers for image: {image_path}")
            return []

        centers_lab_uint8 = np.uint8(centers_lab)
        centers_bgr_uint8 = cv2.cvtColor(centers_lab_uint8.reshape(-1, 1, 3), cv2.COLOR_LAB2BGR)
        bgr_palette = centers_bgr_uint8.reshape(-1, 3)

        # Return hex strings
        hex_palette = []
        for color in bgr_palette:
            b, g, r = color
            hex_code = f"#{int(r):02x}{int(g):02x}{int(b):02x}"
            hex_palette.append(hex_code)

        return hex_palette

    except Exception as e:
        print(f"[ERROR] Could not generate color palette for {image_path}: {e}")
        return []


def valid_upload(file):
    """Check the image before saving it or passing it to a provider."""
    if not file.filename or not allowed_file(file.filename):
        return False
    try:
        with Image.open(file.stream) as image:
            if image.format not in {"PNG", "JPEG", "WEBP", "GIF"}:
                return False
            image.verify()
        return True
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False
    finally:
        file.stream.seek(0)
