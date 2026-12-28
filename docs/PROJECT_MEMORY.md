# AI Image Suite

## Current handoff

**Hosted media implemented.** Supabase has seven private tables with RLS. Verified credentials, synthetic media links and rollback with `python -m scripts.check_supabase --test-write`. Security advisor clean. No data migrated. Hosted Flask requires Cloudinary for non-OCR analysis, generation and server edits. See [media guide](connections/cloudinary.md), `media.py` and `storage.py`. Cloudinary ping accepted. Recovery, isolation and cleanup tested offline.

Maintain [connection guides](connections/README.md) with each integration change. Give every connection a Markdown file covering prerequisites, setup, data flow, verification and troubleshooting. Update the index.

Pending live synthetic upload check with approval, durable server storage for OCR and palette, zero-cost model hosting and deployment. Preserve laptop data and confirm before transferring any of it.

Flask image workspace for desktop and Android browsers. Priorities are speed, straightforward navigation, privacy and a recruiter-friendly demo.

Implement one change, test it, update memory, review for private or unrelated files, commit descriptively, push to the existing GitHub repository and verify the remote commit. Report pending work.

- Startup supports Wi-Fi links and quieter request logs. Both HTTP listeners were tested on a temporary port. The earlier preview helper was also tested on a phone.
- Phase 1.1 added Cloudflare verification, SMTP login and error classification to `scripts/check_keys.py`. Offline by default. All eight online checks ran. Keep individual account results private.
- Phase 1.2 uses `static/js/ai-text.js` for Analyzer and saved Q&A. Marked supplies tokens only. Construct formatting with DOM nodes, keep labels as text, and escape report values in `app/routes/reports.py`. Run `python -m scripts.preview_ui --ai-text-only` for the focused browser check.
- Standard launch from PowerShell is `.\venv\Scripts\python.exe app.py`. Ctrl+C stops both listeners. Optional `WIFI_PREVIEW_NETWORK` is local configuration for trusted Wi-Fi. Debug stays laptop-only. Check running processes when asked, never infer port status from this note.
- Run `.\venv\Scripts\python.exe -m unittest discover -s tests -q` and use `scripts/preview_ui.py` for relevant browser checks. See [tool guide](tool-experience.md).

## File map and decisions

- Startup in `app.py` and `app/dev_server.py`. Local accounts in PostgreSQL, history in SQLite, media under `instance/`. Hosted mode uses `IMAGE_SUITE_DATABASE_URL` for accounts and history. See `app/config.py`, `app/history_db.py`, `supabase/migrations/` and [setup](connections/supabase.md). The checker alone reads `.env.supabase`. Photos are separate.
- Feature handlers in `app/routes/`, providers in `app/services/`. UI in `templates/`, `static/js/` and `static/css/`. Shared navigation uses `_nav.html`, `_tool_finder.html` and `workspace.js`.
- Analyzer uses `analysis.py`, `analyzer.js`, `local-ocr.js`, `ocr-layout.js` and `local_ocr.py`. Browser English OCR, selectable labeled boxes, uncertain fragments, edits and export. App saves scans. AI OCR archived and disabled by user choice. Keep AI correction design-only unless requested. Object boxes use YOLO in `vision.py`.
- Generation uses `generation.py` and `stability_processor.py`. Auto tries Cloudflare then Pollinations with manual selection available. Captions use Groq then Gemini in auto mode. Editor supports crop, resize and backgrounds. Palette supports local sampling and export.

## Suggested backlog in priority order

1. Local security follow-up deferred after Phase 1.3 read-only review. Consider a dedicated local database role, loopback binding, firewall scope, maintenance updates and credential rotation separately. Preserve data, shared password and phone access.
2. Performance. Benchmark OCR worker reuse and poster passes, compare fast and accurate YOLO, review unused weights before removal, defer libraries, compress samples and evaluate parallel tasks.
3. Simplify results. Merge duplicate tags, label AI estimates, consolidate editing and filters, move expensive bulk actions into advanced options.
4. Mobile UI. Compact dashboard, pinned tools, collapsible results, accessible Generate button, loading/cancel, undo, OCR search/zoom, history selection and consistent icons.
5. Explore photo reuse across tools, local-only mode, tool suggestions, provider dashboard and installable app. Then deployment and GitHub presentation.
