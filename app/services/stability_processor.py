import base64
import logging
import os
import re
import time
import uuid
from io import BytesIO
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import requests
from dotenv import load_dotenv
from PIL import Image, ImageOps

load_dotenv()

HF_API_KEY = os.getenv("HF_API_KEY")

if not HF_API_KEY:
    print("[WARNING] HF_API_KEY not found in .env file.")

HEADERS = {"Authorization": f"Bearer {HF_API_KEY}"}

# Use Hugging Face Router for inference
ROUTER_BASE = "https://router.huggingface.co/hf-inference/models"

# ============================================================
# FALLBACK MODEL CHAINS (Free alternatives on HuggingFace)
# If one model fails/rate-limits, the next one is tried automatically
# ============================================================

# Text-to-Image models (ordered by quality, all FREE on HF Inference API)
TEXT_TO_IMAGE_MODELS = [
    "stabilityai/stable-diffusion-xl-base-1.0",  # Primary: Stability AI SDXL
    "black-forest-labs/FLUX.1-schnell",  # FLUX.1 Schnell (fast, high quality)
    "prompthero/openjourney-v4",  # OpenJourney (Midjourney-style)
    "dreamlike-art/dreamlike-photoreal-2.0",  # Dreamlike Photoreal
    "runwayml/stable-diffusion-v1-5",  # SD 1.5 (reliable fallback)
    "CompVis/stable-diffusion-v1-4",  # SD 1.4 (very stable)
]

# Image-to-Image models
IMAGE_TO_IMAGE_MODELS = [
    "stabilityai/stable-diffusion-xl-refiner-1.0",  # Primary: SDXL Refiner
    "runwayml/stable-diffusion-v1-5",  # SD 1.5 img2img
    "timbrooks/instruct-pix2pix",  # InstructPix2Pix (edit with text)
    "CompVis/stable-diffusion-v1-4",  # SD 1.4 fallback
]

# Upscaling models
UPSCALING_MODELS = [
    "stabilityai/stable-diffusion-x4-upscaler",  # Primary: SD x4 upscaler
    "caidas/swin2SR-realworld-sr-x4-64-bsrgan-psnr",  # Swin2SR (good quality)
]

# Legacy single URLs (for backward compatibility)
TEXT_TO_IMAGE_API_URL = f"{ROUTER_BASE}/{TEXT_TO_IMAGE_MODELS[0]}"
IMAGE_TO_IMAGE_API_URL = f"{ROUTER_BASE}/{IMAGE_TO_IMAGE_MODELS[0]}"
UPSCALING_API_URL = f"{ROUTER_BASE}/{UPSCALING_MODELS[0]}"

# ============================================================
# POLLINATIONS AI - UPDATED INTEGRATION (Gen.pollinations.ai)
# https://pollinations.ai - Generative AI Platform
# ============================================================
POLLINATIONS_API_URL = "https://gen.pollinations.ai/image"
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY")

POLLINATIONS_MODELS = {
    "pollinations_flux": "flux",
    "pollinations_turbo": "z-image-turbo",
    "pollinations": "z-image-turbo",  # Older clients
}
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
IMAGE_PROVIDERS = {"auto", "cloudflare_flux", "huggingface", *POLLINATIONS_MODELS}


class GenerationError(Exception):
    """Safe, user-facing message. Never echo a provider URL, prompt or key."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class CloudflareUnavailable(GenerationError):
    """Only availability failures can send an Auto prompt to the backup."""


def _save_image(content, folder, crop_size=None):
    try:
        with Image.open(BytesIO(content)) as image:
            extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(image.format)
            if not extension or image.width * image.height > 25_000_000:
                raise ValueError
            image.load()
            if crop_size and image.size != crop_size:
                output = BytesIO()
                ImageOps.fit(image.convert("RGB"), crop_size).save(output, "JPEG", quality=95)
                content, extension = output.getvalue(), "jpg"
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise GenerationError("The provider returned an unreadable image. Try again.") from exc
    path = Path(folder) / f"{uuid.uuid4()}.{extension}"
    path.write_bytes(content)
    return path.name


def _cloudflare_failure(response):
    """Keep provider messages private. They can echo prompts and other inputs."""
    status = response.status_code
    code = None
    flagged = False
    try:
        error = response.json()["errors"][0]
        raw = error["code"]
        flagged = "your output has been flagged" in str(error.get("message", "")).lower()
        if isinstance(raw, (int, str)) and re.fullmatch(r"[0-9]{1,6}", str(raw)):
            code = int(raw)
    except (ValueError, KeyError, IndexError, TypeError):
        pass
    logging.getLogger(__name__).warning(
        "Cloudflare AI HTTP %s code %s output_flagged=%s", status, code or "unknown", flagged
    )
    detail = f"Cloudflare {status}" + (f" / {code}" if code else "")
    if flagged:
        return GenerationError(
            "Cloudflare blocked the generated result during its safety check. "
            f"Try a different image or edit. ({detail})", 422
        )
    message = {
        3036: "Daily free AI quota used up. Try after the daily reset.",
        3040: "The model is busy. Try again in a few minutes.",
        5035: "This model requires a paid Workers plan.",
        5007: "This model is unavailable. Check the model settings.",
    }.get(code) or {
        400: "The model could not complete this request. Try a different prompt or image.",
        403: "Access denied. Check the account and model permissions.",
        404: "Model not found. Check the model settings.",
        413: "Request too large. Try a smaller crop.",
        429: "AI usage limit reached. Try later.",
    }.get(status, "Request rejected. Share this error code for troubleshooting.")
    if status == 429:
        return CloudflareUnavailable(f"{message} ({detail})", 429)
    if status in (401, 402, 408) or 500 <= status < 600:
        return CloudflareUnavailable(f"Cloudflare is unavailable. Check access or try later. ({detail})", 503)
    return GenerationError(f"{message} ({detail})", 422)


def _cloudflare_image(model, **payload):
    if not CLOUDFLARE_API_TOKEN or not re.fullmatch(r"[a-fA-F0-9]{32}", CLOUDFLARE_ACCOUNT_ID):
        raise CloudflareUnavailable("Cloudflare is not configured on this server.", 503)
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}"
        f"/ai/run/@cf/black-forest-labs/{model}"
    )
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"},
            **payload,
            timeout=(10, 90),
            allow_redirects=False,
        )
    except requests.Timeout as exc:
        raise CloudflareUnavailable("Cloudflare timed out. Please try later.", 504) from exc
    except requests.RequestException as exc:
        raise CloudflareUnavailable("Could not reach Cloudflare. Please try later.") from exc

    if response.status_code != 200:
        raise _cloudflare_failure(response)
    try:
        data = response.json()
        if data["success"] is not True:
            raise GenerationError("Cloudflare declined the generation request.")
        return base64.b64decode(data["result"]["image"], validate=True)
    except (ValueError, KeyError, TypeError) as exc:
        raise GenerationError("Cloudflare returned an invalid image response.") from exc


def edit_with_cloudflare(stream, prompt):
    """Send one small, metadata-free reference directly to Klein. Never fall back."""
    try:
        with Image.open(stream) as image:
            if image.format not in ("JPEG", "PNG", "WEBP") or max(image.size) >= 512:
                raise ValueError
            if max(image.size) > 4 * min(image.size):
                raise GenerationError("Choose a crop between 1:4 and 4:1 for AI editing.", 400)
            reference = ImageOps.exif_transpose(image).convert("RGB")
            reference.info.clear()
            encoded = BytesIO()
            reference.save(encoded, "PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise GenerationError("Use a preview smaller than 512 pixels per side.", 400) from exc

    scale = 1024 / max(reference.size)
    width, height = (round(edge * scale / 16) * 16 for edge in reference.size)
    content = _cloudflare_image(
        "flux-2-klein-4b",
        data={"prompt": prompt, "width": width, "height": height},
        files={"input_image_0": ("preview.png", encoded.getvalue(), "image/png")},
    )
    try:
        with Image.open(BytesIO(content)) as result:
            if result.format not in ("JPEG", "PNG", "WEBP") or max(result.size) > 1920:
                raise ValueError
            output = BytesIO()
            result.convert("RGB").save(output, "PNG")
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise GenerationError("Could not read the AI edit. Your photo is unchanged.") from exc


def _generate_with_cloudflare(prompt, folder, width, height):
    content = _cloudflare_image("flux-1-schnell", json={"prompt": prompt, "steps": 4})
    # FLUX.1 Schnell on Workers AI returns a square. Fit without stretching.
    crop_size = (width, height) if width != height else None
    return _save_image(content, folder, crop_size)


def _generate_with_pollinations(prompt, save_path_dir, width=1024, height=1024, model="flux"):
    if not POLLINATIONS_API_KEY:
        raise GenerationError("Pollinations is not configured. Check the server API key.", 503)
    params = {
        "model": model,
        "width": width,
        "height": height,
        "seed": time.time_ns() % 2147483647,
        "nologo": "true",
    }
    try:
        response = requests.get(
            f"{POLLINATIONS_API_URL}/{quote(prompt, safe='')}",
            params=params,
            headers={"Authorization": f"Bearer {POLLINATIONS_API_KEY}"},
            timeout=(10, 120),
            allow_redirects=False,
        )
    except requests.Timeout as exc:
        raise GenerationError(
            "Generation timed out. Check history before trying again.", 504
        ) from exc
    except requests.RequestException as exc:
        raise GenerationError("Could not reach Pollinations. Please try later.") from exc

    if response.status_code in (401, 403):
        raise GenerationError("Check the Pollinations key and its image permissions.", 503)
    if response.status_code == 402:
        raise GenerationError(
            "Not enough eligible Pollinations credit for this request. Check your Quest balance or key budget.",
            402,
        )
    if response.status_code == 429:
        raise GenerationError("Pollinations is rate limited. Wait a moment before retrying.", 429)
    if response.status_code in (400, 413, 414, 422):
        raise GenerationError(
            "Pollinations rejected this request. Try a shorter prompt or a different format.", 422
        )
    if response.status_code != 200 or not response.headers.get("Content-Type", "").startswith(
        "image/"
    ):
        raise GenerationError("No image returned. Try another model or try again later.")
    return _save_image(response.content, save_path_dir)


def _post(url: str, headers: dict, **kwargs) -> requests.Response:
    return requests.post(url, headers=headers, timeout=120, **kwargs)


def _handle_api_error(response: requests.Response) -> str:
    """A helper function to parse API errors robustly."""
    error_message = f"API Error ({response.status_code})"
    try:
        error_data = response.json()
        api_error = error_data.get("error", "An unknown error occurred")
        # sometimes errors are lists
        if isinstance(api_error, list):
            api_error = api_error[0]
        estimated_time = error_data.get("estimated_time", 0)
        if estimated_time and estimated_time > 0:
            error_message += f": {api_error} The model is currently loading, please try again in {int(estimated_time)} seconds."
        else:
            error_message += f": {api_error}"
    except Exception:
        # fallback to raw text (often HTML or plain text)
        error_message += f": {response.text}"
    return error_message


def generate_image_from_prompt(
    prompt: str,
    save_path_dir: str,
    params: Optional[dict] = None,
    style: str = None,
    model_provider: str = "auto",
) -> tuple[str, str]:
    """Return the saved filename and the provider that produced it."""
    params = params or {}
    width, height = params.get("width", 1024), params.get("height", 1024)
    if model_provider in ("auto", "cloudflare_flux"):
        try:
            return _generate_with_cloudflare(
                prompt, save_path_dir, width, height
            ), "cloudflare_flux"
        except CloudflareUnavailable:
            if model_provider != "auto" or not POLLINATIONS_API_KEY:
                raise
            model_provider = "pollinations_flux"
    if model_provider in POLLINATIONS_MODELS:
        filename = _generate_with_pollinations(
            prompt,
            save_path_dir,
            model=POLLINATIONS_MODELS[model_provider],
            width=width,
            height=height,
        )
        return filename, model_provider
    if model_provider != "huggingface":
        raise GenerationError("Choose a supported image model.", 400)
    if HF_API_KEY:
        payload = {"inputs": prompt, "parameters": params}
        for model_id in TEXT_TO_IMAGE_MODELS:
            try:
                response = _post(f"{ROUTER_BASE}/{model_id}", headers=HEADERS, json=payload)
            except requests.RequestException:
                continue
            if response.status_code == 200 and response.headers.get("Content-Type", "").startswith(
                "image/"
            ):
                return _save_image(response.content, save_path_dir), model_provider
            if response.status_code in (401, 402, 403):
                break
    raise GenerationError(
        "Hugging Face could not generate an image. Check the token and available credits.", 503
    )


def generate_image_from_image(
    image_path: str,
    prompt: str,
    save_path_dir: str,
    params: Optional[dict] = None,
    style: str = None,
    model_provider: str = "auto",
) -> str:
    """
    Generates an image variation (img2img) based on an input image + prompt.
    FALLBACK ORDER:
    1. HuggingFace img2img models
    2. Pollinations AI (uses Gemini to describe source image + style)
    """
    import json

    last_error = None

    # Parse model provider to set specific Pollinations model
    kwargs = {}
    if model_provider == "pollinations_turbo":
        kwargs["model"] = "z-image-turbo"
    elif model_provider == "pollinations_flux":
        kwargs["model"] = "flux"
    elif model_provider == "pollinations":  # Legacy fallback
        kwargs["model"] = "z-image-turbo"

    # Skip HuggingFace if Pollinations is explicitly requested
    if model_provider and model_provider.startswith("pollinations"):
        print(f"[IMG2IMG] User selected Pollinations ({model_provider}). Skipping HuggingFace.")
        pass
    else:
        # Try HuggingFace img2img models first
        for model_id in IMAGE_TO_IMAGE_MODELS:
            api_url = f"{ROUTER_BASE}/{model_id}"
            try:
                print(f"[IMG2IMG] Trying model: {model_id}")

                with open(image_path, "rb") as f:
                    files = {"image": (os.path.basename(image_path), f, "application/octet-stream")}
                    data = {"inputs": prompt}
                    if params:
                        data["parameters"] = json.dumps(params)

                    response = _post(api_url, headers=HEADERS, files=files, data=data)

                # Success
                if response.status_code == 200 and response.headers.get(
                    "Content-Type", ""
                ).startswith("image/"):
                    filename = f"{uuid.uuid4()}.jpg"
                    save_path = os.path.join(save_path_dir, filename)
                    with open(save_path, "wb") as out:
                        out.write(response.content)
                    print(f"[IMG2IMG] SUCCESS with model: {model_id}")
                    return filename

                # HuggingFace quota exceeded
                elif response.status_code == 402:
                    print("[IMG2IMG] HuggingFace quota exceeded! Switching to Pollinations...")

                    break

                # Model loading/busy or error - try next
                elif response.status_code in [429, 500, 502, 503, 504]:
                    error_msg = _handle_api_error(response)
                    print(f"[IMG2IMG] Model busy/error ({model_id})")
                    last_error = error_msg
                    continue

                else:
                    error_msg = _handle_api_error(response)
                    print(f"[IMG2IMG] Failed ({model_id}): {error_msg}")
                    last_error = error_msg
                    continue

            except requests.exceptions.Timeout:
                print(f"[IMG2IMG] Timeout ({model_id})")
                last_error = f"Timeout with {model_id}"
                continue
            except Exception as e:
                print(f"[IMG2IMG] Exception ({model_id}): {e}")
                last_error = str(e)
                continue

    # FALLBACK: Use Pollinations with AI-described prompt from source image
    print("[IMG2IMG] Trying Pollinations AI fallback...")
    try:
        from .ai_provider import generate_prompt_from_image

        # Get Gemini/Groq to describe the source image and create a prompt
        print("[IMG2IMG] Using AI to describe source image for Pollinations...")
        image_description = generate_prompt_from_image(
            image_path, prompt_type="recreate", target_style=style
        )

        if image_description and not image_description.startswith("Error"):
            # Combine with user's original prompt/style
            if prompt and prompt.strip():
                combined_prompt = f"{image_description}, {prompt}"
            else:
                combined_prompt = image_description

            # Generate with Pollinations
            pollinations_model = kwargs.get("model", None)

            # If provider was specific (pollinations_turbo/flux), kwargs['model'] should already be set correctly
            # by the caller (generate_image_from_prompt logic isn't fully reused here, so we must ensure consistency)

            return _generate_with_pollinations(
                combined_prompt,
                save_path_dir,
                model=pollinations_model or "flux",
            )
        else:
            raise Exception(f"Could not describe source image: {image_description}")

    except Exception as pollinations_error:
        raise Exception(
            f"All img2img failed. HuggingFace: {last_error}. Pollinations: {pollinations_error}"
        )


def upscale_image(image_path: str, save_path_dir: str, params: Optional[dict] = None) -> str:
    """
    Upscales an image using upscaler models.
    FALLBACK: Tries each model in UPSCALING_MODELS until one succeeds.
    """
    import json

    last_error = None

    for model_id in UPSCALING_MODELS:
        api_url = f"{ROUTER_BASE}/{model_id}"
        try:
            print(f"[UPSCALE] Trying model: {model_id}")

            with open(image_path, "rb") as f:
                files = {"image": (os.path.basename(image_path), f, "application/octet-stream")}
                data = {}
                if params:
                    data["parameters"] = json.dumps(params)

                response = _post(api_url, headers=HEADERS, files=files, data=data)

            # Success
            if response.status_code == 200 and response.headers.get("Content-Type", "").startswith(
                "image/"
            ):
                filename = f"upscaled_{uuid.uuid4()}.jpg"
                save_path = os.path.join(save_path_dir, filename)
                with open(save_path, "wb") as out:
                    out.write(response.content)
                print(f"[UPSCALE] ✓ Success with model: {model_id}")
                return filename

            # Model loading/busy or error - try next
            elif response.status_code in [429, 500, 502, 503, 504]:
                error_msg = _handle_api_error(response)
                print(f"[UPSCALE] Model busy/error ({model_id}): {error_msg}")
                last_error = error_msg
                continue

            else:
                error_msg = _handle_api_error(response)
                print(f"[UPSCALE] Failed ({model_id}): {error_msg}")
                last_error = error_msg
                continue

        except requests.exceptions.Timeout:
            print(f"[UPSCALE] Timeout ({model_id})")
            last_error = f"Timeout with {model_id}"
            continue
        except Exception as e:
            print(f"[UPSCALE] Exception ({model_id}): {e}")
            last_error = str(e)
            continue

    raise Exception(f"All upscaling models failed. Last error: {last_error}")


# Example usage (do not include API key in code repos)
if __name__ == "__main__":
    out_dir = "outputs"
    os.makedirs(out_dir, exist_ok=True)

    # small smoke test - you'll want to run these selectively
    try:
        img_filename, provider = generate_image_from_prompt(
            "A fantasy castle on a cliff at sunset, ultra-detailed", out_dir
        )
        print("Text->Image saved to:", img_filename, provider)
    except Exception as e:
        print("Text->Image error:", e)

    # For img2img/upscale use real local files and smaller tests
