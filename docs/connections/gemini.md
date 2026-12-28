# Gemini for image descriptions and questions

[All connections](README.md) · **Backup for Groq in Auto mode**

The [provider router](../../app/services/ai_provider.py) can send Gemini an image and prompt, a follow-up question about a photo, or a text-only prompt. A successful Groq caption ends that request without calling Gemini. Gemini can also be selected directly.

## Connect

1. Choose the intended project in [Google AI Studio](https://aistudio.google.com/apikey) and create a key with Gemini API access. See [Google's key guide](https://ai.google.dev/gemini-api/docs/api-key).
2. Add the following to the private backend settings. On a laptop use `.env`. Keep a single `AI_PROVIDER` line shared with [Groq](groq.md). The model below is the current app default.

```dotenv
AI_PROVIDER=auto
GEMINI_API_KEY=YOUR_GEMINI_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
```

3. Restart Flask and run the [key checks](README.md#configure-and-check-api-keys). The online **Gemini** check reads the model list without sending a photo.

## Verify the actual feature

Temporarily set `AI_PROVIDER=gemini`, restart and request **Analyze → AI description** for a synthetic image. Check for a meaningful caption. This sends the photo to Gemini and may consume quota. Restore `auto` and restart to return to Groq-first routing.

If the model is unavailable, verify the exact image-capable model ID granted to the project and update `GEMINI_MODEL`. If Google reports a leaked key, replace it in the backend and revoke the exposed key. Gemini does not automatically correct browser OCR results.

[Gemini client](../../app/services/gemini_processor.py) · [Analyzer route](../../app/routes/analysis.py)
