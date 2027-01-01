# Imagga for photo keywords

[All connections](README.md) · **Optional Analyzer task**

**Analyze → Auto tags** sends a JPEG copy to Imagga. Flask uses the returned upload ID to request English keywords and confidence scores. The Analyzer requests up to eight tags. Object boxes come from [YOLO](model-hosting.md).

## Connect

1. Open the [Imagga dashboard](https://imagga.com/profile/dashboard) and collect the API key and secret as a pair. Check tagging access and the usage allowance. See the [API reference](https://docs.imagga.com/).
2. Save both fields in the backend environment or the laptop's private `.env`.

```dotenv
IMAGGA_API_KEY=YOUR_IMAGGA_KEY
IMAGGA_API_SECRET=YOUR_IMAGGA_SECRET
```

3. Restart Flask and follow the [key checks](README.md#configure-and-check-api-keys). The online **Imagga** check reads `/v2/usage` without uploading a photo.

## Verify the actual feature

The live API returned pyramid, symbol and sign for a drawing of a sailboat. The strongest confidence was 48.16%. Treat tags as suggestions and judge relevance separately from request success.

Use a synthetic picture of a bicycle. Clear the other Analyzer tasks, select **Auto tags** and run the analysis. Look for relevant keywords in the results. This test sends the image to Imagga, may use quota and can also create a [Cloudinary copy](cloudinary.md).

If the usage check works but tags are missing, check access to uploads and tagging separately. Review the provider's remaining allowance and try a clear image with one obvious subject.

[Image preparation and API calls](../../app/services/imagga_processor.py) · [Analyzer route](../../app/routes/analysis.py)
