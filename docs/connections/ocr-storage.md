# Private OCR storage

[All connections](README.md) · **Tested with a local disk and separate Flask processes. Hosted verification pending.**

Laptop installs keep their existing files in `instance/media`. These steps are for a hosted Flask backend with [Supabase](supabase.md) configured. They do not migrate existing scans.

## Connect a private disk

1. Choose a persistent volume that survives restarts and redeployments. Check storage charges first. Every Flask worker serving the same history must have access to the same files. A host offering only temporary disk space cannot keep these scans by itself.
2. Mount the volume on the Flask host. Create a dedicated directory on it with two subdirectories named `uploads` and `processed`. Give the Flask service account read, write and delete access. Keep the directory outside the source tree, publicly served paths and temporary media folders. Use real directories for both subdirectories.
3. In the backend environment, set `IMAGE_SUITE_OCR_DIR` to the absolute path of that dedicated directory. For example, with the volume mounted at `/mnt/private`, the layout could be

   ```text
   /mnt/private/scans/             ← IMAGE_SUITE_OCR_DIR
       uploads/
       processed/
   ```

4. Keep `IMAGE_SUITE_MEDIA_DIR` separate for temporary processing. Restart Flask. The app checks the scan directories but cannot tell how long the host will keep the disk. It does not recreate missing scan folders.

## What gets saved

**Analyze → Read text** uses browser OCR. Flask validates the result and saves the original and any labeled image on the private disk. Combined scans also save detection and segmentation outputs there. Supabase holds ownership, extracted text, coordinates and file references. OCR scans skip automatic Cloudinary storage. Selecting additional AI tasks can still send the photo to their providers.

Flask copies the files before committing history. A failed copy or database transaction triggers cleanup of the new disk files. Request cleanup removes temporary files. If the process crashes mid-write, check for incomplete files before deleting anything. Back up the volume and database together.

## Verify

1. Run `.\venv\Scripts\python.exe -m unittest discover -s tests -k hosted_ocr -q` for offline checks using temporary folders, a test database and synthetic images.
2. On a hosted preview, use a disposable account and a synthetic text card. Select only **Read text**. Confirm the original appears in `uploads` and, when lines are found, the marked image appears in `processed`.
3. Restart or redeploy the preview with fresh temporary storage. Open History and download the PDF. Confirm the text, photo and boxes are still present.
4. A second signed-in account should receive HTTP 404 for both image links. Delete the test record as the owner and verify both files and links are gone. Leave existing user files untouched.

If a scan returns HTTP 503, check the mount, both directory names, permissions and free space. Restore the original volume before retrying a failed deletion. If the images disappear after a restart, verify the same volume is mounted on every worker. The history database alone cannot recreate the original photo.

[Configuration](../../app/config.py) · [Storage and ownership](../../app/services/media.py) · [Deletion](../../app/services/storage.py)
