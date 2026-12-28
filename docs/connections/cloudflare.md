# Cloudflare Workers AI for image generation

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
