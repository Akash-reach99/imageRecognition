# Local PostgreSQL and SQLite

[All connections](README.md) · **Default laptop setup**

Flask uses PostgreSQL for accounts and verification. It creates SQLite history separately. You can work locally without connecting Supabase.

## First setup

1. Install Python 3.13 and PostgreSQL. In pgAdmin, connect to the local server and create the database `image_suite` if it is missing. Use a login that can create tables in that database. Reuse an existing setup without resetting it.
2. Follow the [installation commands](../../README.md#quick-start) once. Open PowerShell in the project folder. Generate a unique local session secret with the command below. Keep its output private.

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

3. Edit the existing `.env`. Use a URL-encoded database password. A PostgreSQL connection string goes in the configuration file. Never paste it into a browser.

```dotenv
SECRET_KEY=REPLACE_WITH_GENERATED_VALUE
DATABASE_URL=postgresql://APP_USER:ENCODED_PASSWORD@localhost:5432/image_suite
FLASK_DEBUG=0
```

4. Configure [SMTP](smtp.md) for new accounts. Leave the process variable `IMAGE_SUITE_DATABASE_URL` unset for local mode.

## Start and verify

```powershell
.\venv\Scripts\python.exe app.py
```

The first part launches the project's Python with its installed packages. The second part runs Flask. No activation command is required. Open [the local app](http://127.0.0.1:5000/) while PowerShell stays open. Press **Ctrl+C** to stop.

After sign-in, inspect a count in pgAdmin's Query Tool for `image_suite` with `SELECT count(*) FROM public."user"` on a default installation. Use the app's History page for analyses. SQLite saves those in `analysis_history.db`. Media files live under `instance/media/`.

If connection fails, check the PostgreSQL service, port and login in pgAdmin. A pgAdmin server password belongs to the database role. An app account signs in to Flask separately.

[Settings](../../app/config.py) · [Startup](../../app/__init__.py) · [History](../../app/history_db.py)
