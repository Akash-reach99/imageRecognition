# Hugging Face for image generation

[All connections](README.md) · **Optional manual generator**

Choose Hugging Face to send a prompt to the Hugging Face inference router. The app tries its configured text-to-image models in order. It stops on the first successful image or an access or payment error. The default Auto flow uses [Cloudflare](cloudflare.md) and [Pollinations](pollinations.md).

## Connect

1. Open [Hugging Face token settings](https://huggingface.co/settings/tokens). Create a token with permission to call [Inference Providers](https://huggingface.co/docs/inference-providers/en/index). Check your inference allowance and the model's availability.
2. Edit the private laptop `.env` or set the same variable on the backend. The app reads `HF_API_KEY`.

```dotenv
HF_API_KEY=YOUR_HUGGING_FACE_TOKEN
```

3. Restart Flask and run the [key checks](README.md#configure-and-check-api-keys). The online **Hugging Face** check calls `/api/whoami-v2`. It confirms token identity only.

## Verify the actual feature

With zero credits, stop after the identity check unless the dashboard confirms an available allowance. Otherwise select **Generate → Model → Hugging Face**, enter `A green apple on a white plate` and check the preview and History. A live request may consume credits.

For HTTP 401 or 403, check token validity and inference permissions. For HTTP 402, check billing and credits before retrying. If a model cannot be served, compare the available models with `TEXT_TO_IMAGE_MODELS` in the [generation client](../../app/services/stability_processor.py).

[Generation route](../../app/routes/generation.py) · [Model choices](../../templates/generate.html)
