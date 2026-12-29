# Vercel and GitHub

[All connections](README.md) · **Planning guide. Public deployment pending.**

Vercel can build from GitHub. The repository supplies code. A complete installation still needs database access, persistent media, working models and server-side settings.

## Import the code

1. Verify the desired [GitHub commit](github.md). Sign in to [Vercel](https://vercel.com/new) and choose the intended team.
2. Select **Import Git Repository**. Authorize access to the intended repository and select `Akash-reach99/imageRecognition`. Confirm the code comes from `main`.
3. Check the project name, root directory `./` and **Flask** preset. Seeing an import form confirms repository selection. Deployment still needs a successful build and runtime checks.

## Before choosing Deploy

- Compare the built Python package, request sizes, memory and processing time with [Vercel function limits](https://vercel.com/docs/functions/limitations) and the [Flask guide](https://vercel.com/docs/frameworks/backend/flask). Verify the full workload fits the chosen plan. Keep heavy inference on a suitable backend if needed.
- Configure [Supabase](supabase.md) with a host-reachable connection and a certificate path valid on that host. Add `IMAGE_SUITE_DATABASE_URL` and a separate `SECRET_KEY` to backend environment variables. A laptop file path cannot be reused on the host.
- Set up [Cloudinary](cloudinary.md), a writable `IMAGE_SUITE_MEDIA_DIR` for temporary files and [model hosting](model-hosting.md). Hosted OCR also needs a [private persistent volume](ocr-storage.md) at `IMAGE_SUITE_OCR_DIR`. If the runtime only offers temporary disk, run Flask on a backend with a persistent volume. Confirm a restart preserves every required photo.
- Add [email](smtp.md) and selected provider secrets separately. Use separate test data and credentials for previews. Check that debug mode is off, HTTPS works and sign-in limits are shared across workers. Review costs before enabling any paid option.

## How to verify a future deployment

Check the deployed commit and logs. On a preview, register a test user, verify email, upload a sample, reopen History after a restart and confirm a second user cannot access it. Test OCR, detection, editing and generation separately. Confirm deletion removes the intended test assets. Promote only after the required checks pass.

If the build fails, inspect dependency size and the first build error. If the page loads but sign-in fails, inspect database TLS, secure cookies and email settings. If photos disappear, inspect persistent storage and ownership links. Keep secrets out of log excerpts.

[GitHub deployment behavior](https://vercel.com/docs/git/vercel-for-github) · [Flask startup](../../app/__init__.py)
