# Cloudinary photo storage

[All connections](README.md) · **Hosted storage implemented. Live upload and recovery check pending.**

The database remembers which image belongs to which account. Cloudinary can hold the actual image bytes. Losing a local file is recoverable only if the corresponding cloud asset and its database link exist.

## Connect

1. Open the [Cloudinary Console](https://console.cloudinary.com/). Select one product environment and collect its cloud name, API key and API secret together. Check its storage and delivery allowance.
2. Set all three values in the backend. For a laptop, edit `.env` and restart Flask. Hosted Flask needs the three environment variables on the server alongside the [Supabase settings](supabase.md). The database checker's `.env.supabase` file is separate.

```dotenv
CLOUDINARY_CLOUD_NAME=YOUR_CLOUD_NAME
CLOUDINARY_API_KEY=YOUR_API_KEY
CLOUDINARY_API_SECRET=YOUR_API_SECRET
```

3. Run the [key checks](README.md#configure-and-check-api-keys). The online **Cloudinary** result tests a ping. An accepted ping alone cannot confirm that an upload succeeded.
4. For hosted mode, apply the [private media migration](../../supabase/migrations/20261228132223_private_media_links.sql) after the first two migrations. Skip it when already applied. Verify with `python -m scripts.check_supabase --test-write` using the project environment. This tests disposable links and rolls them back without transferring an image.

## What gets saved

| Action | Laptop | Hosted Flask |
| --- | --- | --- |
| Analyze without OCR | Original saved locally with optional cloud copy | Private original, detection overlay, mask and plot when produced |
| Analyze with Read text | Local media | Server files only, even for combined scans. Selected AI tasks can still send inputs to their providers |
| Generate | Optional cloud copy of result | Private result and any uploaded reference photo |
| Server-side edits | Local output | Private output with separate ownership |
| Browser exports and palette | Browser downloads or server files | Same flow. No automatic Cloudinary copy |

Hosted mode activates with `IMAGE_SUITE_DATABASE_URL`. Flask uploads with Cloudinary's [authenticated delivery type](https://cloudinary.com/documentation/control_access_to_media). Primary links live in `cloud_assets`, related links in `history_media` and server edits in `standalone_media.cloud_url`. The app checks ownership and retrieves image bytes on the server. Signed download links stay out of browser responses.

When a required upload fails, hosted Flask returns a storage error and attempts to remove new copies from that request. A database write failure also triggers cleanup. Temporary copies are removed at request teardown. The laptop keeps its existing local fallback. Older public links need a separate review.

Deleting a history item removes its linked assets. An editor output has its own owner and survives deletion of the source. Hosted account deletion attempts to remove those separate outputs too. If cleanup fails, some files may already have been removed. Review the account before retrying.

## Verify recovery

1. Run `.\venv\Scripts\python.exe -m unittest discover -s tests -k hosted` from the project root. The tests use fake cloud storage, temporary databases and synthetic images.
2. The optional live command `.\venv\Scripts\python.exe -m scripts.test_cloudinary_flow` uploads a synthetic PNG, checks unsigned access is denied, retrieves the image through Flask's helper and attempts deletion even if verification fails. It consumes provider resources. If cleanup fails, inspect the test asset in `ai-image-suite/tests`.
3. To test the full app separately, use a disposable hosted account and a synthetic photo. In Analyze, select only **File details**. Verify an authenticated asset appears under `ai-image-suite/uploads`. This consumes storage and may use quota.
4. Restart the test server and open History and the PDF. The owner should see the photo. A second account opening the same app image URL should receive HTTP 404.
5. Delete only the test history entry. Verify that the asset is gone from Cloudinary and that the old app link no longer works. Never delete existing laptop files to simulate a restart.

**Before public deployment**, verify live delivery and deletion and provision persistent private disk space for OCR and any server palette files that must survive restarts. A temporary file system alone cannot retain them.

[Upload code](../../app/services/cloudinary_helper.py) · [Owner checks](../../app/services/media.py) · [Cloudinary access controls](https://cloudinary.com/documentation/control_access_to_media)
