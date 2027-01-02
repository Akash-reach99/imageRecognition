# Vercel and GitHub

[All connections](README.md) · **[Coming Soon page](https://image-recognition-sable.vercel.app) live. Protected preview built.**

The [preview entrypoint](../../vercel_preview.py) runs a smaller version of Flask. The laptop still uses `app.py` and `requirements.txt`. The preview uses Python 3.12 and [pyproject.toml](../../pyproject.toml). It accepts requests up to 4 MiB and uses temporary disk for processing. Keep uploads comfortably below 4 MiB to leave space for form fields.

| Available with the required settings | Requires the full server |
| --- | --- |
| Login, account history, photo descriptions, metadata, palette, generation, crop, resize and AI Edit | OCR with persistent scan history, object detection, segmentation and model-based background removal |

Direct requests for unavailable analysis tasks stop before contacting any AI provider. The browser still needs a signed-in user for private tools. Use synthetic images and isolated accounts in a preview.

## Connect the project

Production serves an isolated static build. The public HTML and both images matched the local files. The app login route returned 404. [vercel.json](../../vercel.json) disables [automatic Git deployments](https://vercel.com/docs/project-configuration/git-configuration#git.deploymentenabled) for `main` only. Pushes to `preview/vercel` deploy the Flask app with Preview secrets.

After a merge, verify that the public deployment ID is unchanged and the homepage still matches `landing/index.html`. A manual deployment or promotion can replace this page. Keep Preview credentials separate and review the production checklist before launch. To resume automatic releases, remove the `main` exclusion in a reviewed change when ready to publish.

In Vercel **Deployments**, select the latest ready Preview for that branch and open it while signed in. Anonymous requests redirect to Vercel authentication. The preview explicitly selects psycopg2. Hosted signup succeeded after the verification email was found in Spam. Prefer a signed-in browser because the CLI curl command can create persistent automation access.

To reproduce the temporary page, use an empty folder outside the application source. Copy the linked project's ignored `.vercel/project.json` there. Put `landing/index.html`, `static/showcase/alpine-drive.jpg` and `static/showcase/alpine-cutout.png` together under `.vercel/output/static/`. Use this `.vercel/output/config.json` file.

```json
{"version":3,"routes":[{"src":"^/$","dest":"/index.html"},{"handle":"filesystem"}]}
```

For an approved public release, run `npx.cmd vercel deploy --prebuilt --prod` from that isolated folder. Verify the public URL without a signed-in session.

To reconnect a Windows checkout, use PowerShell in the repository root. Enter the team slug from the dashboard when prompted. Skip login if already signed in.

```powershell
npx.cmd vercel login
$team = Read-Host "Vercel team slug"
npx.cmd vercel project ls --scope $team
npx.cmd vercel link --scope $team --project image-recognition --yes
git check-ignore .env.local .vercel/project.json
```

The link may create a local `.env.local` with a Vercel token. Keep it and the `.vercel` directory private. Do not import these files into the dashboard.

If the GitHub connection is ever missing from the linked project, verify the repository with `git remote get-url origin` and run [Vercel Git connect](https://vercel.com/docs/cli/git) using `npx.cmd vercel git connect https://github.com/Akash-reach99/imageRecognition.git --scope $team --project image-recognition`. Check **Settings → Git** and **Deployments** afterwards.

1. In the [Vercel dashboard](https://vercel.com/dashboard), choose the intended team and look for the existing project first. Under **Settings → Git**, verify the repository is `Akash-reach99/imageRecognition` and check which branch deploys to production. Seeing the GitHub import form alone does not confirm a project exists.
2. If missing, review [Import Git Repository](https://vercel.com/new) for that repo. Check project name, root directory `./`, **Flask** preset and default build and output settings. Avoid duplicating an existing project.
3. Stop before **Deploy**. Check the branch and commit shown on the import screen. [Vercel targets Production for the first deployment](https://vercel.com/docs/deployments/environments#first-deployment), even from a non-production branch. That deployment uses Production variables. Only proceed when the intended first release and its access settings are confirmed.
4. Once the project has a deployment, a push to a non-production branch normally creates a Preview. Check the actual target and commit in **Deployments**. A failed first deployment also counts while it remains in the project.

## Preview environment

The 15 settings cover the database, session signing, email, photo storage, Cloudflare, Imagga, Groq, Gemini and Pollinations. Keep them sensitive and scoped to Preview. To check the names and scopes again, use `npx.cmd vercel env ls` in the linked folder. New settings apply on the next deployment.

Live checks from the laptop confirmed Supabase access through the preview configuration, SMTP login, Cloudinary private upload and recovery with cleanup, Cloudflare generation and AI editing. Imagga returned tags but missed the subject. These checks used local provider credentials. Test image operations and History in a signed-in Vercel session separately.

For subsequent preview builds, add individual values under **Environment Variables** for **Preview**. Preview-only settings are unavailable to the first deployment. Keep test credentials separate from production credentials. Never upload the laptop's entire environment file.

For a bulk import, use a private `.env.preview` file containing only the three required settings below. Encode certificate line breaks as literal `\n` in a single line. Check the **Preview** scope for all three entries before saving. Configure email, media and AI providers separately. Remove the extra local copy after verification.

| Setting | How to configure |
| --- | --- |
| `IMAGE_SUITE_DATABASE_URL` | [Supabase](supabase.md) restricted role and `sslmode=verify-full`. Use the transaction pooler for serverless connections. Keep the app role's project suffix. Remove the laptop-specific `sslrootcert` query parameter when supplying the CA below. |
| `IMAGE_SUITE_DB_CA_PEM` | Paste the public database CA certificate, including the BEGIN and END lines. The preview recreates the certificate in a temporary directory. Use the certificate that validates the chosen host. |
| `SECRET_KEY` | Separate random preview signing key of at least 32 characters. |
| [SMTP](smtp.md) | Set `MAIL_USERNAME` and `MAIL_PASSWORD` for verification codes. The app defaults to Gmail with STARTTLS on port 587. |
| [Cloudinary](cloudinary.md) | Set `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` and `CLOUDINARY_API_SECRET` together for photo storage. |
| [Cloudflare](cloudflare.md) | Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` for AI Edit and generation. |
| [Imagga](imagga.md) | Set `IMAGGA_API_KEY` and `IMAGGA_API_SECRET` for tags. |
| Captions | Configure [Groq](groq.md) with `GROQ_API_KEY` and [Gemini](gemini.md) with `GEMINI_API_KEY` for fallback. |
| Generation fallback | Configure [Pollinations](pollinations.md) with `POLLINATIONS_API_KEY`. |

All three passed local read-only authentication. Rotate their credentials before a public release. [Hugging Face](hugging-face.md) remains disabled in Preview after its identity check returned HTTP 401. Verify a replacement token before adding it.

The entrypoint enables preview mode automatically. Neither the laptop `DATABASE_URL` nor an OCR disk path is needed. [Upload exclusions](../../.vercelignore) keep laptop settings, private media, weights and the full dependency file out of the CLI upload. Check the [Flask build](https://vercel.com/docs/frameworks/backend/flask) logs for the selected entrypoint, headless OpenCV and the actual bundle size. If the builder pulls PyTorch, check the root directory and dependency selection before retrying.

## Local checks

Run these from the project root. The browser test uses a temporary SQLite database, a sample photo and a simulated AI response.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -k vercel -q
.\venv\Scripts\python.exe -m scripts.preview_ui --vercel-only
```

A local check resolved 59 Linux x86-64 Python 3.12 wheels totaling about 421 MiB unpacked. This estimate excludes source files and build overhead. Compare the actual build against [Vercel limits](https://vercel.com/docs/functions/limitations). The local read-only database check used a temporary CA file. Repeat it from the host with the intended preview connection.

## How to verify a future deployment

Check the deployed commit and logs. Register a test user, verify email, upload a sample, reopen History after a restart and confirm a second user cannot access it. Test editing and generation separately. Confirm deletion removes only test assets. For the full app, provision [model hosting](model-hosting.md) and [private OCR storage](ocr-storage.md) before testing detection, background removal and scan recovery. Review shared sign-in limits before production.

If the build fails, inspect dependency size and the first build error. If the page loads but sign-in fails, inspect database TLS, secure cookies and email settings. If photos disappear, inspect persistent storage and ownership links. Keep secrets out of log excerpts.

[GitHub deployment behavior](https://vercel.com/docs/git/vercel-for-github) · [Flask startup](../../app/__init__.py)
