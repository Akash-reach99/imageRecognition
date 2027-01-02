# AI Image Suite

## Current handoff

Local viewer Links tab verified with mock clicks and masking. Preview URL pinned.

**[Vercel](connections/vercel.md)** Production serves Coming Soon. `vercel.json` disables Git deployments from `main`. Keep releases manual. Protected signup succeeded. [OTP](connections/smtp.md) reached Spam. Fifteen Preview-only settings. Groq, Gemini and Pollinations passed authentication. Rotate before public release. Hugging Face needs a replacement token. No hosted admin.

Generate & Edit shares one page. Legacy `/edit` opens `/generate#editor`. In-browser editor handoff. Create variation runs 1-3 sequential requests (default 1), with thumbnails, separate History and stop after current. 81 tests and desktop/touch mocks passed. [Klein](connections/cloudflare.md) edits skip History. Flagged outputs have separate errors. Live style quality pending.

Hosted OCR needs a [private volume](connections/ocr-storage.md) at `IMAGE_SUITE_OCR_DIR`. Combined scans skip Cloudinary. Offline restart verified. Live mount pending.

Palette map, theme and CSS run locally. Server refinement keeps no photo.

[Cloudinary](connections/cloudinary.md) synthetic recovery and deletion verified. Supabase has seven private tables with RLS. No migration of laptop data.

See [GitHub manual](connections/github.md) for PRs and contribution checks. Maintain [connection guides](connections/README.md) with each integration change. Give every connection a Markdown file covering prerequisites, setup, data flow, verification and troubleshooting. Update the index.

Full app needs [model hosting](connections/model-hosting.md), a scan volume and two-account restart checks. Confirm before transferring laptop data.

Flask image workspace for desktop and Android browsers. Priorities are speed, straightforward navigation, privacy and a recruiter-friendly demo.

Implement one change, test it, update memory, review for private or unrelated files, commit descriptively, push to the existing GitHub repository and verify the remote commit. Report pending work.

- Wi-Fi links and quieter logs tested.
- `scripts/check_keys.py` defaults to offline checks. Keep individual account results private.
- `static/js/ai-text.js` builds Analyzer and saved Q&A with DOM nodes. Marked supplies tokens only. Escape report values in `app/routes/reports.py`.
- Standard launch from PowerShell is `.\venv\Scripts\python.exe app.py`. Ctrl+C stops both listeners. Optional `WIFI_PREVIEW_NETWORK` is local configuration for trusted Wi-Fi. Debug stays laptop-only. Check running processes when asked, never infer port status from this note.
- Run `.\venv\Scripts\python.exe -m unittest discover -s tests -q` and use `scripts/preview_ui.py` for relevant browser checks. See [tool guide](tool-experience.md).

## File map and decisions

- Startup in `app.py` and `app/dev_server.py`. Local accounts in PostgreSQL, history in SQLite, media under `instance/`. Hosted mode uses `IMAGE_SUITE_DATABASE_URL` for accounts and history. See `app/config.py`, `app/history_db.py`, `supabase/migrations/` and [setup](connections/supabase.md). The checker alone reads `.env.supabase`. Photos are separate.
- Feature handlers in `app/routes/`, providers in `app/services/`. UI in `templates/`, `static/js/` and `static/css/`. Shared navigation uses `_nav.html`, `_tool_finder.html` and `workspace.js`.
- Analyzer uses `analysis.py`, `analyzer.js`, `local-ocr.js`, `ocr-layout.js` and `local_ocr.py`. Browser English OCR, selectable labeled boxes, uncertain fragments, edits and export. App saves scans. AI OCR archived and disabled by user choice. Keep AI correction design-only unless requested. Object boxes use YOLO in `vision.py`.
- Generation uses `generation.py` and `stability_processor.py`. Auto tries Cloudflare then Pollinations. Captions use Groq then Gemini in auto mode.

## Suggested backlog in priority order

1. Local security follow-up deferred after Phase 1.3 read-only review. Consider a dedicated local database role, loopback binding, firewall scope, maintenance updates and credential rotation separately. Preserve data, shared password and phone access.
2. Performance. Benchmark OCR worker reuse and poster passes, compare fast and accurate YOLO, review unused weights before removal, defer libraries, compress samples and evaluate parallel tasks.
3. Simplify results. Merge duplicate tags, label AI estimates, consolidate editing and filters, move expensive bulk actions into advanced options.
4. Mobile UI. Compact dashboard, pinned tools, collapsible results, accessible Generate button, loading/cancel, undo, OCR search/zoom, history selection and consistent icons.
5. Explore photo reuse across tools, local-only mode, tool suggestions, provider dashboard and installable app. Then deployment and GitHub presentation.
