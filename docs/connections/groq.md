# Groq for image descriptions and questions

[All connections](README.md) · **First choice for captions in Auto mode**

When you choose **Analyze → AI description**, Flask sends the picture and the question or instructions to Groq. Groq can also turn a reference photo into a prompt for the image generator. **Read text** uses a separate browser OCR flow.

## Connect

1. Create a project key in [Groq Console](https://console.groq.com/keys). Follow the [Groq quickstart](https://console.groq.com/docs/quickstart) if this is your first key.
2. Set these values in the laptop's private `.env` or in the hosted backend's environment. Edit the existing `AI_PROVIDER` line once. Use `auto` for Groq followed by [Gemini](gemini.md).

```dotenv
AI_PROVIDER=auto
GROQ_API_KEY=YOUR_GROQ_KEY
```

3. Restart Flask. Follow the [key checks](README.md#configure-and-check-api-keys). The online **Groq** check requests a model list. An accepted result confirms that this request worked.

## Verify the actual feature

For a Groq-only test, set `AI_PROVIDER=groq`, restart and try **AI description** with a synthetic image of a red circle. Check that the answer describes the image. This sends an image externally and can use quota. Restore `auto` and restart when finished.

The app requests `qwen/qwen3.8-27b` in [groq_processor.py](../../app/services/groq_processor.py). If listing models works but captions fail, check that this ID is available to your account and accepts images.

In Auto mode, a missing client, exception, empty result or recognized error response lets [the router](../../app/services/ai_provider.py) try Gemini. That can send the same input to both services. To study the switch without a key or network request, run the [offline demo](../../learning/01-ai-fallback/demo.py).

```powershell
.\venv\Scripts\python.exe learning\01-ai-fallback\demo.py
```
