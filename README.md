# LifeDrop — Blood Donor Website

LifeDrop is a Flask, SQLite, HTML, CSS, and JavaScript website for donor accounts, an opt-in members-only donor directory, and hospital locations. The existing pages and features are preserved.

## Repository layout

- `lifedrop-blood-donor-website/blood_donor_site/` — Flask application, templates, static assets, requirements, and tests.
- `lifedrop-blood-donor-website/backend/blood_donor/server.py` — optional local backend launcher.
- `render.yaml` — Render Blueprint for the production web service and persistent disk.
- `.gitignore` — excludes database files, secrets, and Python-generated files.

## Run locally on Windows

Open PowerShell in the repository root:

```powershell
cd .\lifedrop-blood-donor-website\blood_donor_site
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:BLOOD_DONOR_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
python app.py
```

Visit <http://127.0.0.1:5001>. The database is created at `blood_donor_site\instance\donors.sqlite3` by default. To create a local administrator before the first start, set both values in PowerShell (use an email not already registered and a password of at least 12 characters):

```powershell
$env:BLOOD_DONOR_ADMIN_EMAIL = "admin@example.com"
$env:BLOOD_DONOR_ADMIN_PASSWORD = "<your-private-password>"
```

The optional shared backend launcher serves the same app and database on port 5002:

```powershell
cd ..\backend\blood_donor
$env:BLOOD_DONOR_PORT = "5002"
python server.py
```

Run the automated tests from `blood_donor_site`:

```powershell
python -m unittest discover -s tests -v
```

## Deploy to GitHub

The repository is `Munishwarm20/blood-donor-finder-zip-file`. From the repository root, review changes and push the deployment files and source:

```powershell
git status
git add .gitignore README.md render.yaml lifedrop-blood-donor-website lifedrop-blood-donor-website.zip
git commit -m "Prepare LifeDrop for Render deployment"
git push origin main
```

SQLite databases, environment files, and Python caches are ignored. Never add a real database, password, or secret key to GitHub.

## Deploy to Render

1. Push the repository to GitHub and give Render access to the private repository.
2. In Render, choose **New → Blueprint**, select this repository and the `main` branch, and apply the `render.yaml` Blueprint at the repository root.
3. The Blueprint builds from `lifedrop-blood-donor-website/blood_donor_site`, installs `requirements.txt`, and starts the app with Gunicorn on Render's `$PORT`.
4. Provide `BLOOD_DONOR_ADMIN_EMAIL` and `BLOOD_DONOR_ADMIN_PASSWORD` when prompted. Use a unique admin email and a password of at least 12 characters. Render generates `BLOOD_DONOR_SECRET_KEY`.
5. Deploy and wait for the `/health` check to pass. Render displays the public `onrender.com` URL on the service page.

The Blueprint uses a paid `0.5c-512mb` web-service plan because Render persistent disks are not available on the free web-service plan. It mounts a 1 GB disk at `/var/data`, stores SQLite at `/var/data/donors.sqlite3`, and configures one Gunicorn worker because this app uses SQLite. A disk-backed Render service is single-instance; use a managed database instead if you later need multiple instances or higher availability.

### Existing database records

The local database used by the app is `lifedrop-blood-donor-website/blood_donor_site/instance/donors.sqlite3`. It remains untouched locally and is excluded from Git. Render creates its own database on the persistent disk; it does not automatically receive local records. If you need those records online, make a SQLite backup and transfer it securely to the Render disk before accepting traffic. Do not commit the backup to GitHub. The older `backend/blood_donor/instance/donors.sqlite3`, if present, is not used by the shared launcher; reconcile any records from it with the active database offline before migration.

Tables are initialized with `CREATE TABLE IF NOT EXISTS`, which preserves compatible existing tables and records. Keep a separate backup before any migration. Render disk contents persist across deploys, but deleting the disk deletes its data.

## Security and application notes

- Production requires `BLOOD_DONOR_SECRET_KEY`; the Blueprint generates it and enables secure session cookies behind Render's proxy.
- Passwords are stored as Werkzeug hashes, not plaintext. Admin accounts are provisioned from environment variables, not public signup.
- CSRF tokens protect form submissions. Donors are listed only when they explicitly opt in; their contact details are available to signed-in members only.
- Hospital locations are directory listings, not live blood-stock data. Call a facility to verify inventory and eligibility.
- This application is not a medical service. Donor eligibility and blood availability must be confirmed by licensed providers.
