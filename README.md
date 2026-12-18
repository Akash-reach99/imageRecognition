# AI Image Suite

A Flask workspace for analyzing, generating, and editing images. Extract color palettes and camera metadata, run YOLO detection and segmentation, ask questions about an image, and export a PDF from history.

**[Setup](#quick-start) · [Integrations](#choose-integrations) · [Development guide](docs/development.md) · [Model weights](weights/README.md)**

![AI Image Suite homepage with an interactive photo preview and four image tools](docs/images/homepage.png)

The homepage includes a sample photo with illustrative detection labels. Switch between the original, objects, palette and monochrome views without making an AI request.

## What you can do

| Tool | Result |
| --- | --- |
| Image analyzer | Find objects, extract text, inspect metadata and ask follow-up questions about a photo. |
| Color palette | Extract ten colors and copy their hex codes. |
| Image generator | Turn a text prompt or reference photo into a new image. |
| Background removal | Isolate a subject and save a transparent PNG. |
| History and storage | Search by tag, download PDF reports and manage saved images. |

## Quick start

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

## Choose integrations

| Feature | Configuration |
| --- | --- |
| Captions and questions | In `auto` mode, Groq Qwen 3.8 27B receives requests first. If unavailable or unsuccessful, Gemini 3.5 Flash-Lite receives the image or prompt. Set `AI_PROVIDER` to `groq` or `gemini` to use only one provider. |
| Image tags | Imagga key and secret |
| Image generation | Hugging Face or Pollinations |
| Cloud storage | Set all three Cloudinary values to enable automatic uploads |
| Local processing | Palette, metadata, and local YOLO inference work without an AI API key |

## Storage and privacy

| Location | Data |
| --- | --- |
| PostgreSQL | Accounts, password hashes and temporary verification records |
| `analysis_history.db` (SQLite) | History, tags and image references |
| `instance/media/` | Uploaded, generated and processed files |
| Cloudinary (optional) | Authenticated copies of uploaded originals and generated images |

Keep `.env`, databases, user media and audit reports out of version control. Back up both databases and local media together.

The app checks the signed-in account before serving images, including editor output and thumbnails. A copied app link works only for its owner. New media lives in `instance/media/`. History remains available after a refresh. The analyzer and generator no longer restore the previous result from shared browser storage.

When configured, Cloudinary receives originals and generated images as authenticated uploads. Flask retrieves cloud copies on the owner's behalf. External AI providers receive inputs for the features you select. Use non-sensitive images for testing.

Older public Cloudinary links may still work outside the app. Restrict or migrate those assets separately. Keep legacy `static/uploads`, `static/generated` and `static/processed` folders off public web servers. Flask blocks direct requests to them.

## Development

The Flask app lives in [app/](app/). Routes are organized by feature in [app/routes/](app/routes/), and providers and media handling live in [app/services/](app/services/). The web interface uses [Jinja templates](templates/) and [local browser dependencies](static/vendor/README.md).

Open the [offline Learning Center](learning/index.html) to explore AI provider fallback. Lesson 01 includes three simulations, a code walkthrough, practice questions and a standalone Python demo.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
.\venv\Scripts\python.exe scripts/check_keys.py
.\venv\Scripts\python.exe scripts/check_keys.py --online
```

Tests use temporary databases and mock external calls. The default key check only inspects settings. Online checks query provider metadata without generating content. They do not test email delivery, model permissions, or future expiration dates.

See [the project guide](docs/development.md) for the code layout, maintenance commands, and limitations.
