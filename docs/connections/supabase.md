# Supabase PostgreSQL

[All connections](README.md) · **Direct connection verified. Hosting pending.**

The existing project has already been provisioned. Go straight to [Check the connection](#check-the-connection) to verify it. Repeating the provisioning steps can cause errors or change credentials.

Flask can use a single Supabase PostgreSQL database for accounts, pending verification codes, history, tags, image links and file ownership. Flask still handles authentication and checks who owns each record. Only the backend connects to the private `image_suite` schema. Its database role can access all app rows. Keep the connection string out of the browser.

Photo files stay separate. This setup creates no Storage buckets and copies no local data. Existing Cloudinary uploads still depend on the tool and its configuration. A hosted app needs persistent storage for any files that must survive restarts.

## Provision a fresh database

1. For a separate installation, open the [Supabase dashboard](https://supabase.com/dashboard), select the intended organization and check the quoted price. For a zero-cost setup, proceed only if the quote is zero. Create a project near the backend and keep the administrator password private.
2. Apply all SQL files in [supabase/migrations](../../supabase/migrations) in filename order using the migration tool or SQL Editor as an administrator. The first creates the restricted login, private schema, six tables and access policies. The second aligns the OTP digest with Flask. The third adds a seventh table for related images and a private link column for editor outputs. Skip already applied migrations.
3. Set a unique random password for the restricted role with [psql](https://www.postgresql.org/docs/current/app-psql.html) using the command below while connected as an administrator. It prompts privately. This is a psql command, so run it outside the SQL Editor.

```text
\password image_suite_app
```

4. Open **Connect** in the project and copy the host, database and port from the [connection settings](https://supabase.com/docs/guides/database/connecting-to-postgres). Replace the administrator username with the app role. Flask authenticates directly with PostgreSQL.
5. Download the [database CA certificate](https://supabase.com/docs/guides/platform/ssl-enforcement) and place it in `instance/supabase-ca.crt` for local checks. Use the absolute path on the actual machine running Flask. Keep `verify-full` enabled so the certificate and host are checked.
6. Pick the direct URL on a network with IPv6 or the shared transaction pooler URL for a serverless backend. URL-encode the password and certificate path separately. Replace every placeholder.

```text
postgresql://image_suite_app:ENCODED_PASSWORD@DIRECT_HOST:5432/postgres?sslmode=verify-full&sslrootcert=CA_PATH
postgresql://image_suite_app.PROJECT_REF:ENCODED_PASSWORD@POOLER_HOST:6543/postgres?sslmode=verify-full&sslrootcert=CA_PATH
```

The direct URL and the shared pooler use different username formats. Keep the project reference suffix for the shared pooler.

## Check the connection

For a fresh local check, create the ignored file `.env.supabase` beside `app.py`. Reuse it if already configured. Use a separate random `SECRET_KEY` of at least 32 characters, generated as shown in [local setup](local.md).

```dotenv
IMAGE_SUITE_DATABASE_URL=REPLACE_WITH_ONE_COMPLETE_URL
SECRET_KEY=REPLACE_WITH_UNIQUE_CLOUD_SECRET
```

Run from the project root. If the process already has `IMAGE_SUITE_DATABASE_URL`, the checker uses that environment instead of the file. Confirm the target before the optional write test.

```powershell
.\venv\Scripts\python.exe -m scripts.check_supabase
.\venv\Scripts\python.exe -m scripts.check_supabase --test-write
```

The first command checks read access and role permissions. The second also tests synthetic password and OTP verification, history, tags and media links in a rolled-back transaction. Sequence numbers may advance. Neither command sends mail or uploads images.

Expect `Connected to the private schema with the restricted app role.` The second test also reports `Test rows rolled back.` Both checks passed on the direct connection. Email delivery and a hosted pooler connection require separate verification.

If connection fails, check the host, port, role suffix and certificate path. For missing tables, inspect the `image_suite` schema and migration history. Do not switch to an administrator account to make the app start.

## Select the database

The normal laptop launch uses `.env` as before. Only the checker reads `.env.supabase`. For hosting, set both variables in the backend environment **before importing Flask**. Set mail and provider secrets separately. Use HTTPS for the secure session cookies. Set `IMAGE_SUITE_MEDIA_DIR` to a writable directory if the default `instance/cloud-media` is unavailable.

Database setup alone does not deploy the web server, configure file persistence or host the AI models.

[Flask settings](../../app/config.py) · [Database routing](../../app/history_db.py) · [Test script](../../scripts/check_supabase.py) · [Media storage](cloudinary.md)
