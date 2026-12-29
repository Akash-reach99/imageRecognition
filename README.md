# AI Image Suite

A Flask workspace for analyzing, generating, and editing images. Crop and resize photos in the browser, remove or replace backgrounds, and export PNGs. Extract colors and camera metadata, run YOLO detection and segmentation, ask questions about an image, and export a PDF from history.

**[Setup](#quick-start) · [Connection guides](docs/connections/README.md) · [Integrations](#choose-integrations) · [Development guide](docs/development.md) · [Model weights](weights/README.md)**

![AI Image Suite homepage with an interactive photo preview and four image tools](docs/images/homepage.png)

The homepage includes a sample photo with illustrative detection labels. Switch between the original, objects, palette and monochrome views without making an AI request.

## What you can do

| Tool | Result |
| --- | --- |
| Image analyzer | Find objects, extract text, inspect metadata and ask follow-up questions about a photo. |
| Color palette | See where each shade appears, estimate its coverage and preview a website theme with copyable CSS. |
| Image generator | Generate from text or a reference, choose a style and shape, then add a caption or filter locally. |
| Photo editor | Crop, resize or replace a background. With [AI Edit](docs/connections/cloudflare.md#edit-a-photo-with-flux2-klein-4b), describe a change and compare the result before downloading a PNG. |
| History and storage | Search by tag, download PDF reports and manage saved images. |

Open **Tools** on mobile or press **Ctrl+K** on desktop. Search by task in English or Hinglish. Try **bg hatao**, **text nikalo** or **rang**. The [tool guide](docs/tool-experience.md) explains photo reuse, on-device previews and which actions upload images.

### Explore the color map

Open **Palette** and select an orange swatch to highlight the car in the sample. Choose **See theme** to try the color on a light or dark website preview. Copy a single shade, export the full palette or use **Copy theme CSS** for the four website colors. The [map and preview](docs/tool-experience.md#from-photo-to-website-colors) run on your device. **Refine on server** is an optional upload.

![The orange color family highlighted on the sample photo alongside the estimated share of each shade](docs/images/color-map.png)

### Try the text scanner

Open **Analyze → Read text → Try sample** and run a scan. Select a line to find it in the photo, switch to word boxes for a closer look, or crop and rescan a difficult heading. Correct the draft before copying it or exporting a text file.

![A sample assignment with three labeled boxes and the selected due date highlighted in the photo and transcript](docs/images/read-text.png)

English recognition runs in your browser. The app saves the photo, text and boxes in your history. Scans that include OCR skip automatic Cloudinary uploads. If you select additional AI tasks, their providers can still receive the image.

## Quick start

For a hosted database, see [Supabase Postgres setup](docs/connections/supabase.md). The local setup below keeps accounts in PostgreSQL and history in SQLite.

These instructions use Windows PowerShell, Python 3.13 and PostgreSQL. Start PostgreSQL and create a database named `image_suite`. The application account needs permission to create tables there.

### 1. Install the project

Skip the first two commands if you already have this repository open.

```powershell
git clone https://github.com/Akash-reach99/imageRecognition.git
Set-Location imageRecognition
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### 2. Configure the local environment

Generate a secret and copy the result into `SECRET_KEY` in your local `.env`.

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

- Set `DATABASE_URL` to your PostgreSQL connection string using [.env.example](.env.example) as a guide.
- Configure SMTP for new account verification and email login. The first registration requires a working mailbox.
- Add [YOLO weights](weights/README.md) for detection and segmentation. Background removal may download its model on first use.

### 3. Run the app

```powershell
.\venv\Scripts\python.exe app.py
```

Open [localhost:5000](http://localhost:5000). Register and verify your email, then try extracting a palette. Press **Ctrl+C** in the terminal to stop the development server.

**Phone preview on Windows** is optional. On trusted Wi-Fi, set `WIFI_PREVIEW_NETWORK` in your local `.env` to your Wi-Fi adapter's private IPv4 subnet, for example `192.168.1.0/24`. Restart the same command. When the adapter named `Wi-Fi` matches that subnet, the terminal shows a second URL for your phone. Both links stop with **Ctrl+C**.

The preview uses HTTP. Other devices on the matching subnet can reach the login page. Different networks can use the same subnet, so clear this setting before using an untrusted network. Leave it blank for laptop-only access. Debug mode always runs on the laptop only.

## Choose integrations

Open the [step-by-step connection guides](docs/connections/README.md) for required credentials, data flow, verification and troubleshooting. Each service has its own Markdown file.

| Feature | Configuration |
| --- | --- |
| Captions and questions | In `auto` mode, Groq Qwen 3.8 27B receives requests first. If unavailable or unsuccessful, Gemini 3.5 Flash-Lite receives the image or prompt. Set `AI_PROVIDER` to `groq` or `gemini` to use only one provider. |
| Image tags | Imagga key and secret |
| Image generation | Auto uses Cloudflare FLUX, then Pollinations FLUX if unavailable. You can also select either provider, Pollinations Z-Image Turbo, or Hugging Face directly. |
| [Cloud storage](docs/connections/cloudinary.md) | Set all three Cloudinary values for optional laptop uploads. Hosted mode requires these for non-OCR analysis, generation and server-side edits. |
| [Private OCR storage](docs/connections/ocr-storage.md) | Hosted scans require a persistent volume at `IMAGE_SUITE_OCR_DIR`. Laptop scans keep using local storage. |
| Read text | Tesseract.js reads English in the browser. There is no API key or AI fallback for OCR. |
| Local processing | Palette, metadata, and local YOLO inference work without an AI API key |

## Storage and privacy

The table describes the default laptop setup. [Hosted database mode](docs/connections/supabase.md) keeps accounts, history and photo references in PostgreSQL. [Cloudinary](docs/connections/cloudinary.md) handles selected photo files.

| Location | Data |
| --- | --- |
| PostgreSQL | Accounts, password hashes and temporary verification records |
| `analysis_history.db` (SQLite) | History, tags and image references |
| `instance/media/` | Uploaded, generated and processed files |
| Cloudinary (optional) | Authenticated copies of uploaded originals and generated images |

Keep `.env`, databases, user media and audit reports out of version control. Back up both databases and local media together.

The app checks the signed-in account before serving images, including editor output and thumbnails. A copied app link works only for its owner. New media lives in `instance/media/`. History remains available after a refresh. The analyzer and generator no longer restore the previous result from shared browser storage.

When configured, Cloudinary receives originals and generated images as authenticated uploads. Hosted mode also saves reference images, detection overlays, masks and server edits there. Read text scans skip automatic Cloudinary uploads. Flask retrieves cloud copies on the owner's behalf. External AI providers receive inputs for the features you select. Use non-sensitive images for testing.

Older public Cloudinary links may still work outside the app. Restrict or migrate those assets separately. Keep legacy `static/uploads`, `static/generated` and `static/processed` folders off public web servers. Flask blocks direct requests to them.

## Development

The Flask app lives in [app/](app/). Routes are organized by feature in [app/routes/](app/routes/), and providers and media handling live in [app/services/](app/services/). The web interface uses [Jinja templates](templates/) and [local browser dependencies](static/vendor/README.md).

Open the [offline Learning Center](learning/index.html) to explore AI provider fallback. Lesson 01 includes three simulations, a code walkthrough, practice questions and a standalone Python demo.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
.\venv\Scripts\python.exe scripts/check_keys.py
.\venv\Scripts\python.exe scripts/check_keys.py --online
```

Tests use temporary databases and mock external calls. The default key check only inspects settings. With `--online`, the checker queries metadata for seven providers and signs in to SMTP over TLS without sending mail. It checks both user and account token formats for Cloudflare. It never requests generation or uploads photos.

An accepted response confirms only the tested endpoint. It does not guarantee model access, remaining credits, email delivery or future validity. A 401 indicates rejected credentials. A 429 may be temporary. The checker reports expiry or quota issues only when the provider indicates them.

See [the project guide](docs/development.md) for the code layout, maintenance commands, and limitations.
