# AI Image Suite · Connection guides

**Pehli baar setup kar rahe ho?** Start with [local setup](local.md). Open only the guide for the feature you need. Each guide tells you what to collect, where to put it, how data moves and what a successful check proves.

## Pick a connection

| Goal | Guide | Current scope |
| --- | --- | --- |
| Start the app on a laptop | [Local PostgreSQL and SQLite](local.md) | Default setup |
| Open it on a phone | [Wi-Fi preview](wifi.md) | Temporary access on a trusted network |
| Save and share code | [GitHub](github.md) | Hinglish manual for setup, commits, pull requests and contribution checks |
| Store online accounts and history | [Supabase](supabase.md) | Direct database connection tested with synthetic records |
| Keep photos available after a restart | [Cloudinary](cloudinary.md) | Live private recovery and deletion verified. Hosted restart test pending |
| Preserve scans and bounding boxes | [Private OCR storage](ocr-storage.md) | Separate private volume for hosted scans. Restart tested locally |
| Verify registration and sign-in codes | [SMTP email](smtp.md) | Flask sends codes using your mailbox |
| Describe an image or ask questions | [Groq](groq.md) → [Gemini](gemini.md) | Automatic order for captions and questions |
| Generate an image | [Cloudflare](cloudflare.md) → [Pollinations](pollinations.md) | Automatic order when the first provider is unavailable |
| Edit a photo by describing changes | [Cloudflare FLUX.2 Klein](cloudflare.md#edit-a-photo-with-flux2-klein-4b) | Generate sends a resized photo, AI Edit sends the visible crop. Both include instructions and skip History and fallback |
| Choose an alternative generator | [Hugging Face](hugging-face.md) | Manual selection |
| Get photo keywords | [Imagga](imagga.md) | Optional Analyzer task |
| Choose a host for image processing | [Model hosting](model-hosting.md) | Local CPU benchmark and five hosting options. Server test pending |
| Prepare a web preview | [Vercel](vercel.md) | Coming Soon page live. Preview signup verified. Hosted image tests pending |

## Where data goes

- **Laptop** → Flask → PostgreSQL for accounts, SQLite for history, local folders for photos. Some tools also use external providers.
- **Hosted database mode** → Flask → Supabase PostgreSQL for accounts, history and links. A link points to a file. It cannot restore a missing file by itself.
- **Source code** → GitHub → a hosting service once deployed. Pushing a commit does not copy ignored settings or local databases.

## Which provider receives my picture?

- **Analyze** sends the image to Flask. For OCR alone, clear all other tasks, including **AI description**, and select **Read text**. This skips automatic Cloudinary upload and external AI analysis. The app still saves the scan and results to its own history.
- **Palette** runs on your device. **Refine on server** sends the photo to Flask for one request. Flask returns colors without adding the photo to media storage, history or Cloudinary.
- **Generate with a reference** uses [Groq](groq.md) or [Gemini](gemini.md) to describe the reference when needed. The selected image generator receives the resulting text prompt. A plain text prompt skips the reference step.
- **Ask AI to tag the result** can send the generated image to Groq and then Gemini. This [tagging function](../../app/routes/generation.py) has its own provider order. Leave the option off to use prompt keywords.

## Configure and check API keys

1. Open PowerShell in the folder containing `app.py`. Start with [local setup](local.md) if `venv` or `.env` is missing.
2. Copy only the relevant variable names from [.env.example](../../.env.example) into your private `.env`. Replace placeholders in your editor. Restart Flask after changes. Hosted Flask reads its settings from the host's environment.
3. Run the first command to check which settings exist. The second is optional and contacts **all configured services** in [the checker](../../scripts/check_keys.py), including SMTP. It sends no email, uploads no images and requests no generation.

```powershell
.\venv\Scripts\python.exe scripts\check_keys.py
.\venv\Scripts\python.exe scripts\check_keys.py --online
```

| Result | Meaning |
| --- | --- |
| `missing configuration` | At least one required value is absent |
| `configured, unverified` | Values exist locally. The provider has not been contacted |
| `accepted`, `token active` or `SMTP login accepted` | The particular check succeeded. Quota, model access or mail delivery still need separate checks |
| Rejected, expired or unverified | Check account, permissions and the provider's status before retrying |

Use the [separate database checker](supabase.md) for Supabase. Live feature tests can consume quota or create records. Use synthetic inputs and your own test mailbox. Keep passwords, connection strings and tokens out of chat, browser searches, screenshots and Git.

## Keeping these notes current

For each new connection, add one Markdown guide here and link it in the table. Record prerequisites, variables, steps, data flow, checks, failure recovery, source files and outstanding work. Update the matching guide when behavior changes. Describe test results without storing private account information.
