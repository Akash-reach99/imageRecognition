# Cloudflare Workers AI for image generation and editing

[All connections](README.md) · **First generator in Auto mode**

Flask sends a text prompt to the account's Workers AI endpoint for `@cf/black-forest-labs/flux-1-schnell`. It decodes the image, fits the selected shape and records the result in History.

## Connect

1. Sign in to the intended Cloudflare account. Follow the [Workers AI REST setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) to create a Workers AI token. For a custom token, scope Workers AI Read and Edit to that account.
2. Copy the **Account ID** and the token from the same account into the backend environment. For local use, edit `.env`.

```dotenv
CLOUDFLARE_ACCOUNT_ID=YOUR_32_CHARACTER_HEX_ACCOUNT_ID
CLOUDFLARE_API_TOKEN=YOUR_WORKERS_AI_TOKEN
```

3. Restart Flask and follow the [key checks](README.md#configure-and-check-api-keys). The online **Cloudflare** check verifies token status. An active token can still lack model permissions or quota.

## Verify the actual feature

After checking your allowance, use **Generate → Model → Cloudflare FLUX** with the prompt `A red paper boat on a white table`. A successful request returns a preview and creates a History entry. Manual selection keeps this test on Cloudflare.

In **Auto**, missing configuration, connection failures, timeouts and selected service errors such as HTTP 429 can trigger [Pollinations FLUX](pollinations.md) when its key is configured. A rejected prompt or malformed image response ends the attempt. For access errors, check the account ID and token scope before retrying.

[Generation route](../../app/routes/generation.py) · [Provider and fallback logic](../../app/services/stability_processor.py)

## Edit a photo with FLUX.2 Klein 4B

In **Generate & Edit → AI edit**, choose a photo and give an instruction or select a style. The browser sends a PNG copy (longest edge up to 496 px) through Flask to Klein. No caption or fallback provider is involved. Download the result before leaving or generating again. Direct edits skip History. **Create variation** instead describes the photo first and generates a new image from that description. Run `python -m scripts.preview_ui --generator-only` for offline browser checks.

The [editor](../../app/routes/editor.py) uses the same two backend settings. No extra key is required. Choose **Generate & Edit → Photo editor → Try sample → AI Edit**. Describe a change or choose a prompt idea. **Preview AI edit** sends the visible crop and prompt through Flask to [FLUX.2 Klein 4B](https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/). Review **Before** and **After**, then **Discard** or **Use edit**. Save with **Download PNG** before leaving the page.

The browser renders a still PNG with a maximum edge of 496 pixels and a white fill behind transparent areas. Flask strips metadata and sends one [multipart reference](https://developers.cloudflare.com/changelog/post/2026-01-15-flux-2-klein-4b-workers-ai/) named `input_image_0`. The output request uses a 1,024-pixel long edge and rounds the other edge to a multiple of 16. Choose a crop between 1:4 and 4:1. Small details, faces and lettering can change.

Both edit modes share one in-flight request per page. The browser waits up to 110 seconds and respects the app’s Retry-After delay. A timeout can still consume quota. The current prompt and input stay in the open page after an error. The preview uses Cloudflare only. There is no automatic retry, Pollinations fallback, Cloudinary copy or History entry for this action. Other tools retain their own storage behavior. **Discard** cannot undo a request or return its quota. See [shared daily pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/). The app also limits this route to five attempts per IP per five minutes per process. A multi-worker deployment needs shared rate limiting.

Run `.\venv\Scripts\python.exe -m unittest discover -s tests -k ai_edit -q` and `.\venv\Scripts\python.exe -m scripts.preview_ui --ai-edit-only` for offline checks. The latter uses Edge and a mock result. For one live check, use a synthetic card with a red circle and black square. Ask to change just the circle to blue. This uses provider quota. The live route returned a 1,024 × 688 PNG with a blue circle, black square and white background on the test card. If access fails, check the token scope, account and remaining quota before retrying.


### Diagnosing rejected edits

Check the Cloudflare status and numeric code shown in the editor. The app maps several rejections to HTTP 422. Logs include the upstream status, code and an output flag indicator without the raw response or prompt. A safety message appears only when Cloudflare explicitly reports a flagged output. Code 3030 alone is inconclusive. In live testing, identical synthetic wide inputs produced both a valid image and a flagged result. No automatic retry occurs. For quota and capacity errors see [Workers AI errors](https://developers.cloudflare.com/workers-ai/platform/errors/).
