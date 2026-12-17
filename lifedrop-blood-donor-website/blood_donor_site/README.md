# LifeDrop — Blood Donor Website

Flask application for donor accounts, an opt-in members-only donor directory, and hospital-location listings. Templates and static files are served directly by Flask from this directory.

## Run locally on Windows

Open PowerShell in this directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:BLOOD_DONOR_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
python app.py
```

Visit <http://127.0.0.1:5001>. SQLite is created at `instance\donors.sqlite3`. To create an admin account before the first run, set `BLOOD_DONOR_ADMIN_EMAIL` and `BLOOD_DONOR_ADMIN_PASSWORD` in the environment. The password must have at least 12 characters.

Run the test suite with:

```powershell
python -m unittest discover -s tests -v
```

## GitHub and Render

The repository-root `render.yaml` configures the Render Blueprint. Deploy the GitHub repository through **New → Blueprint** in Render; the Blueprint uses Gunicorn, a generated production secret, and a persistent disk mounted at `/var/data`. A paid Render web-service plan is required for that disk. See the repository-root `README.md` for deployment, admin setup, and safe database-migration instructions.

When deploying this directory as a separate repository or from the ZIP, put `render.yaml` at that repository's root and set `rootDir: blood_donor_site` (or omit `rootDir` if this directory itself is the repository root).

## Existing data and privacy

The default database is `instance\donors.sqlite3`; `BLOOD_DONOR_DATABASE` can point it to another path. The app creates missing tables without replacing compatible existing tables. Keep database files and secret values out of GitHub. Donor phone numbers are only visible to signed-in members when the donor opts in. Hospital stock is not live or verified.
