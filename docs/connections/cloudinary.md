# Cloudinary photo storage

[All connections](README.md) · **Selected uploads supported. Full hosted persistence pending.**

The database remembers which image belongs to which account. Cloudinary can hold the actual image bytes. Losing a local file is recoverable only if the corresponding cloud asset and its database link exist.

## Connect

1. Open the [Cloudinary Console](https://console.cloudinary.com/). Select one product environment and collect its cloud name, API key and API secret together. Check its storage and delivery allowance.
2. Set all three values in the backend. For a laptop, edit `.env` and restart Flask.

```dotenv
CLOUDINARY_CLOUD_NAME=YOUR_CLOUD_NAME
CLOUDINARY_API_KEY=YOUR_API_KEY
CLOUDINARY_API_SECRET=YOUR_API_SECRET
```

3. Run the [key checks](README.md#configure-and-check-api-keys). The online **Cloudinary** result tests a ping. An accepted ping alone cannot confirm that an upload succeeded.
4. For an optional end-to-end check, use a synthetic image, choose a non-OCR analysis such as metadata, then open History. Look in Cloudinary for an authenticated asset under `ai-image-suite/uploads`. A second test account should be unable to open the first account's app link.

## What gets saved

| Action | Current behavior |
| --- | --- |
| Analyze without OCR | Saves locally and attempts an authenticated upload of the original |
| Analyze with OCR | Skips that automatic cloud upload, even for combined tasks. Other selected AI tools may still receive the photo |
| Generate | Attempts an authenticated copy of the generated result under `ai-image-suite/generated` |
| Edit, masks and standalone exports | Plan for local files. Cloud recovery is incomplete |

A successful upload adds a reference to `cloud_assets`. Flask checks the signed-in owner before serving a cloud copy. Missing configuration or an upload failure can leave only a local file. Older public URLs need a separate review. Deleting a history item may also delete its cloud asset.

**Before hosting**, test file recovery after a restart, unauthorized access and deletion with disposable fixtures. Decide how to persist private OCR scans, reference images and editor outputs. Keep originals until recovery is verified.

[Upload code](../../app/services/cloudinary_helper.py) · [Owner checks](../../app/services/media.py) · [Cloudinary access controls](https://cloudinary.com/documentation/control_access_to_media)
