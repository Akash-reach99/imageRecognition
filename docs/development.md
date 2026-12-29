# Development guide

## Where changes belong

| Location | Responsibility |
| --- | --- |
| `app.py` | Local entry point |
| `app/__init__.py` and `app/config.py` | Flask setup, extensions, paths, and environment configuration |
| `app/routes/` | HTTP endpoints grouped by feature. Import new modules in the package initializer to register routes |
| `app/services/` | AI providers, image editing, model caching, cloud storage, and media cleanup |
| `app/models.py` | PostgreSQL accounts and login verification |
| `app/history_db.py` | SQLite history locally and PostgreSQL history in hosted mode |
| [Connection guides](connections/README.md) | Setup, verification and troubleshooting for each integration |
| `app/images.py` and `app/tags.py` | Upload validation, metadata, palettes, and tag normalization |
| `templates/` | Jinja pages and shared navigation |
| `static/css/` and `static/js/` | Stylesheets and client scripts. Start with main.css and follow the imports |
| `tests/` | Isolated regression tests |
| `scripts/` | Diagnostics and maintenance utilities |

## How an analysis works

1. A signed-in user submits an image and task list to `/analyze`. The default request limit is 32 MiB.
2. The handler checks the file extension and image contents before saving. Cloud storage is optional.
3. Selected processors return metadata, tags, or annotated images. Each YOLO model loads once per process and serializes predictions to avoid concurrent access to its predictor.
4. History stores a filename and links authenticated primary copies through `cloud_assets`. Hosted mode links references, masks and object overlays in `history_media`. Legacy cloud URLs appear in pages as `cloud-<history id>`. Flask checks ownership before fetching the bytes. Signed download URLs stay on the server.
5. New images go in `instance/media/` locally. [Hosted mode](connections/supabase.md) defaults to `instance/cloud-media/`. The resolver in `app/services/media.py` also reads older local files linked to history. It checks saved fields for masks, annotations and reference images. Standalone editor and palette outputs use `standalone_media`. Old files without a recorded owner stay inaccessible.

Back up local PostgreSQL, SQLite and media together. Hosted mode requires [private Cloudinary storage](connections/cloudinary.md) for non-OCR analysis, generation and server edits. Temporary files are removed at request teardown. Hosted scans need a [private OCR volume](connections/ocr-storage.md). Deleting a history record can delete its cloud assets. Batch cleanup commits per record, so an interrupted batch may have partially completed.

`POST /palette` reads the upload stream and returns only `palette`. Clients should use their local preview in place of the former `image_url`. Flask may buffer a large upload in a temporary file during the request. The app creates no persistent media file or ownership row. Older saved palette files retain their owner checks.

## Sign-in and verification

Local startup creates the `pending_verification` table alongside the existing accounts. Hosted mode requires [database migrations](connections/supabase.md). No account reset is needed. Request a fresh code after upgrading. Old pending sessions are no longer valid.

The browser stores a random reference for each pending login or registration. The server keeps a keyed digest of the code and any pending registration password hash. A code expires after ten minutes, allows five attempts and is consumed on success. A replacement supersedes the previous code for the same address and purpose. Expired rows are cleared when the next code is issued.

The local Flask process also limits password submissions to 12 per IP per five minutes. Registration, login code requests and each verification form have separate limits of five per IP per five minutes. These IP counters reset on restart. Use shared rate limiting before running multiple workers.

Email login requires a working inbox and configured SMTP. Accounts using a placeholder address ending in `.invalid` remain password-only. Login by code does not reset the password.

## Read-only media audit

Run the following in PowerShell at the project root. Omit the last option for a console summary only.

    .\venv\Scripts\python.exe scripts\audit_storage.py --report

Open the local file instance/storage-audit.html in a browser. The report lists relative filenames across all accounts, so keep it private. The script reads SQLite in read-only mode and scans uploads, generated images and processed files under both static and instance/media. It never calls providers. Each report replaces the previous HTML snapshot.

The audit groups same-size files by SHA-256. Extra copies include files that separate history entries may need. Use the linked twin filter to review unlinked files with a byte-identical referenced copy. A missing reference can also reflect an older cloud upload, a standalone edit or an incomplete record. Check the history and keep backups before deciding on any removal. The totals overlap.

## Maintenance

- Run `python scripts/check_db.py` to inspect recent local history in read-only mode.
- The optional `python -m scripts.test_cloudinary_flow` uploads a synthetic test image and attempts to remove it. It is excluded from the normal test suite.
- The reset utility deletes all account tables and can leave history disconnected from its owners. It is never needed for setup.
- For formatting, install Ruff in the virtual environment and run `ruff check app scripts tests app.py` and `ruff format --check app scripts tests app.py`.

## Before public deployment

Serve only CSS, JavaScript, vendor files and the approved showcase assets from the static tree. Keep the three legacy media folders private even when a proxy serves static assets. Review older public Cloudinary assets separately and verify restricted delivery before retiring their original links. Review CSRF protection, rate limits, and email verification. Rotate any secrets previously committed to Git. Use a production WSGI server and plan schema migrations before changing database models.

## Browser checks

Run the preview from the project root on Windows with Edge installed. Install Playwright in the development environment first. The preview uses an isolated account and temporary SQLite databases, starts a loopback server, and closes it at the end. Background removal requires the local U2Net weights and may download them on first use.

    python -m pip install playwright
    python -m scripts.preview_ui --screens

Screenshots go under instance/ and are ignored by Git. Omit --screens to skip saving them. Add --layout-only to skip background removal and the model download. The checks exercise navigation, login, theme persistence, palette extraction, and background removal at several viewport sizes.

The shared head loads suite.js, main.css and Font Awesome. Update the common navigation in templates/_nav.html and workspace styles in static/css/suite.css. The homepage uses a local [sample photo and contact sheet](showcase-assets.md). Its object labels, scores and palette illustrate the controls. The layout lives in static/css/showcase.css. Switching views uses no AI requests. Bundled libraries and license files live in static/vendor/.
