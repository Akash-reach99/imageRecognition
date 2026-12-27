# Hosted database

Flask can use a single Supabase PostgreSQL database for accounts, pending verification codes, history, tags, image links and file ownership. Flask still handles authentication and checks who owns each record. Only the backend connects to the private `image_suite` schema. Its database role can access all app rows. Keep the connection string out of the browser.

Photo files stay separate. This setup creates no Storage buckets and copies no local data. Existing Cloudinary uploads still depend on the tool and its configuration. A hosted app needs persistent storage for any files that must survive restarts.

## Provision a fresh database

1. Apply the SQL files in [supabase/migrations](../supabase/migrations) in filename order using an administrator connection. Skip migrations already recorded in the project.
2. Set a unique random password for the restricted role with `\password image_suite_app` in an administrator psql session. Never put passwords in migrations.
3. Use the [project connection settings](https://supabase.com/docs/guides/database/connecting-to-postgres) and install the provider's trusted CA certificate on the backend. Use a direct connection where IPv6 works, or the transaction pooler for serverless hosting. Replace all placeholders below and URL-encode the password and certificate path.

```text
postgresql://image_suite_app@DIRECT_HOST:5432/postgres?sslmode=verify-full&sslrootcert=CA_PATH
postgresql://image_suite_app.PROJECT_REF@POOLER_HOST:6543/postgres?sslmode=verify-full&sslrootcert=CA_PATH
```

Insert `:ENCODED_PASSWORD` immediately before `@` in the selected template. The certificate path must exist on the machine running Flask.

## Check the connection

For local checks only, put the connection string in `IMAGE_SUITE_DATABASE_URL` and a separate random `SECRET_KEY` of at least 32 characters in the ignored file `.env.supabase`. Run from the project root.

```powershell
.\venv\Scripts\python.exe -m scripts.check_supabase
.\venv\Scripts\python.exe -m scripts.check_supabase --test-write
```

The first command checks read access and role permissions. The second also tests synthetic password and OTP verification, history, tags and media links in a rolled-back transaction. Sequence numbers may advance. Neither command sends mail or uploads images.

## Select the database

The normal laptop launch uses `.env` as before. Only the checker reads `.env.supabase`. For hosting, set both variables in the backend environment **before importing Flask**. Set mail and provider secrets separately. Use HTTPS for the secure session cookies. Set `IMAGE_SUITE_MEDIA_DIR` to a writable directory if the default `instance/cloud-media` is unavailable.

Database setup alone does not deploy the web server, configure file persistence or host the AI models.
