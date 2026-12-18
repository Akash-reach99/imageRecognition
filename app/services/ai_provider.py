# ImageRecognizer/ai_provider.py
"""
Unified AI Provider Interface

This module provides a single interface for AI operations that can switch
between different providers (Gemini, Groq) based on configuration.

Configuration via .env:
    AI_PROVIDER=gemini  # Use Gemini only
    AI_PROVIDER=groq    # Use Groq only
    AI_PROVIDER=auto    # Try Groq first, then Gemini
"""

import os

from dotenv import load_dotenv

load_dotenv()

# Get provider configuration
AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").lower().strip()

print(f"[INFO] AI Provider configured: {AI_PROVIDER}")

# Import both processors
try:
    from .gemini_processor import generate_prompt_from_image as gemini_generate_prompt
    from .gemini_processor import get_gemini_analysis, get_gemini_text_prompt, model

    GEMINI_AVAILABLE = model is not None
except Exception as e:
    print(f"[WARNING] Gemini processor not available: {e}")
    GEMINI_AVAILABLE = False
    get_gemini_analysis = None
    get_gemini_text_prompt = None
    gemini_generate_prompt = None

try:
    from .groq_processor import (
        generate_prompt_from_image_groq,
        get_groq_analysis,
        get_groq_text_prompt,
    )
    from .groq_processor import is_available as groq_is_available

    GROQ_AVAILABLE = groq_is_available()
    if GROQ_AVAILABLE:
        print("[INFO] Groq processor loaded successfully")
    else:
        print("[WARNING] Groq processor loaded but API key not configured")
except Exception as e:
    print(f"[WARNING] Groq processor not available: {e}")
    GROQ_AVAILABLE = False
    get_groq_analysis = None
    get_groq_text_prompt = None
    generate_prompt_from_image_groq = None


ERROR = "Error: AI service unavailable. Please try again later."


def _run(groq_call, gemini_call):
    """Return the answer and its provider, without shared per-request state."""
    providers = {
        "groq": (GROQ_AVAILABLE, groq_call),
        "gemini": (GEMINI_AVAILABLE, gemini_call),
    }
    order = ("groq", "gemini") if AI_PROVIDER == "auto" else (AI_PROVIDER,)
    for name in order:
        if name not in providers:
            return "Error: Unknown AI provider.", None
        available, call = providers[name]
        if not available:
            continue
        try:
            result = call()
            if (
                isinstance(result, str)
                and result.strip()
                and not result.lstrip()
                .lower()
                .startswith(("error:", "an error occurred", "api error"))
            ):
                return result, name
        except Exception as exc:
            print(f"[WARNING] {name} request failed ({type(exc).__name__})")
    return ERROR, None


def analyze_with_provider(image_path, prompt, *, gemini_prompt=None):
    """Allow distinct OCR instructions for different bounding box conventions."""
    return _run(
        lambda: get_groq_analysis(image_path, prompt),
        lambda: get_gemini_analysis(image_path, gemini_prompt or prompt),
    )


def get_ai_analysis(image_path: str, prompt: str) -> str:
    return analyze_with_provider(image_path, prompt)[0]


def get_ai_text_prompt(prompt: str) -> str:
    return _run(lambda: get_groq_text_prompt(prompt), lambda: get_gemini_text_prompt(prompt))[0]


def generate_prompt_from_image(
    image_path: str, prompt_type: str = "describe", target_style: str = None
) -> str:
    return _run(
        lambda: generate_prompt_from_image_groq(image_path, prompt_type, target_style),
        lambda: gemini_generate_prompt(image_path, prompt_type, target_style),
    )[0]


def get_current_provider() -> str:
    return AI_PROVIDER


def get_available_providers() -> dict:
    return {"gemini": GEMINI_AVAILABLE, "groq": GROQ_AVAILABLE, "configured": AI_PROVIDER}
