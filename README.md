# FITTAU demo

FITTAU is a Hebrew-language Flask and MySQL app for a martial arts studio. This snapshot retains the app screens, styles, artwork, and database structure. It's for a demonstration with invented users and training data. Do not connect it to the original FITTAU database, import the original dump, or enter real identification, contact, payment, or health information.

## What the snapshot contains

- Flask app, templates, styles, and SVG artwork. The artwork's embedded metadata was omitted from this copy, and pages do not fetch external fonts.
- `schema.sql`: 13 empty MySQL tables. No users, passwords, plans, time slots, training, purchases, or registrations are included. No report documents or prior Git history are included. In-app reports are still available to managers.
- Environment-based configuration, pinned dependencies, password hashing, explicit manager permissions, and protection for form submissions. Self-registration is off unless deliberately enabled for a demo.

## Start locally

Use Python 3.14.10 (see `.python-version`) and a fresh MySQL 8 database with the `utf8mb4` character set.

1. Create a new database and load `schema.sql` into it as a user allowed to create tables. Example for a database on your machine:

   ```sh
   mysql --host=127.0.0.1 --user=YOUR_SCHEMA_USER --password --database=YOUR_DEMO_DB < schema.sql
   ```

2. Create a virtual environment and install dependencies:

   ```sh
   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Set the variables below in the environment of the app process. Use a separate MySQL runtime user limited to `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on the demo database. Never add real values to Git. For plain HTTP on loopback only, set `FITTAU_LOCAL_HTTP=1` and use `DB_HOST=127.0.0.1`.
4. Run `flask --app app create-manager` to create a manager if you need to log in. Enter invented identity data and a new 15–128 character password at the hidden prompt. Do this from a trusted terminal with access to the demo database. There is no default manager or demo password.
5. Run `gunicorn --bind 127.0.0.1:8000 app:app`, then open `http://127.0.0.1:8000/login`.

| Setting | Value |
| --- | --- |
| `SECRET_KEY` | New random Flask secret, at least 32 characters |
| `DB_HOST`, `DB_PORT` | MySQL host and port (`DB_PORT` defaults to `3306`) |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Demo database and its limited runtime credentials |
| `DB_SSL_CA` | For a remote MySQL host: path to the provider's CA certificate. The app verifies the certificate and hostname. |
| `FITTAU_ALLOW_DEMO_SIGNUP` | Leave unset unless you want to test registration with invented data. Set to `1` only in that case. |

## Deploy a demo to Render

After the clean snapshot is published with permission, create a Python **Web Service** and choose **Public Git Repository**. Use the clean repository URL, not the original private repository. Render does not support automatic deploys for services linked by public URL.

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `gunicorn --bind 0.0.0.0:$PORT app:app`
- **Health check path:** `/healthz` (checks that the app responds; it does not check the database)
- Set `SECRET_KEY` and the MySQL settings in Render's Environment tab. Use a reachable new MySQL 8 database. If uploading the provider CA as a Render Secret File, use `/etc/secrets/your-ca-filename` as the value of `DB_SSL_CA`. Leave `FITTAU_LOCAL_HTTP` unset on Render.
- Prepare the schema and any manager account separately, then sign in to verify the DB connection. Booking and purchase screens start empty. Populate plans and fixed slots with invented demo values if you need to show those flows. There is no payment provider integration.

Use a single instance for this demo. Sessions are stored on local disk and can be cleared when the instance restarts. Use access restrictions for any hosted demonstration that isn't intended to be open to everyone. Before accepting real users, put in place rate limits, a privacy review and access rules for personal data, and production storage and monitoring. This snapshot was tested locally, not deployed to Render.

References: [Flask on Render](https://render.com/docs/deploy-flask), [Render web services](https://render.com/docs/web-services), [Render environment variables and files](https://render.com/docs/configure-environment-variables), [Render Python versions](https://render.com/docs/python-version).
