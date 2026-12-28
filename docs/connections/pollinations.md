# Pollinations for image generation

[All connections](README.md) · **Manual choice and backup for Cloudflare**

The app uses the authenticated image endpoint at `gen.pollinations.ai`. Flask puts the prompt in the URL path and sends the key in an authorization header. Keep private details out of prompts and shared request logs.

## Connect

1. Open [Pollinations keys](https://enter.pollinations.ai/keys). Create a secret key for this backend. Enable image generation and leave unrelated management permissions off. Review the balance, spending limit and expiry. See the [API quickstart](https://gen.pollinations.ai/docs/tag/quick-start).
2. Set this variable in the backend environment or private laptop `.env`.

```dotenv
POLLINATIONS_API_KEY=YOUR_POLLINATIONS_SECRET_KEY
```

3. Restart Flask and follow the [key checks](README.md#configure-and-check-api-keys). The online **Pollinations** check reads key validity through `/account/key`. Check the dashboard separately for available balance and model costs.

## Verify the actual feature

If you have allowance, select **Generate → Model → Pollinations FLUX** and submit `A blue ceramic cup on a plain background`. Look for the generated image and a History entry. **Pollinations Z-Image Turbo** selects the other configured model. Manual selection goes straight to the chosen provider.

**Auto** tries [Cloudflare](cloudflare.md) first, then Pollinations FLUX for eligible failures. If the key is accepted but generation fails, check image permissions, model access, budget and expiry. Each live attempt may use credits.

[Model choices](../../templates/generate.html) · [Request code](../../app/services/stability_processor.py)
