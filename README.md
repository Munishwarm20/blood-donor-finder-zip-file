# LifeDrop Blood Donor Website

A separate, local Flask prototype for donor registration, a members-only opt-in donor directory, and hospital/blood-centre location listings. The existing hand gesture project is unchanged.

## Run on Windows

Extract the ZIP, open PowerShell in the extracted folder, and run:

```powershell
cd .\blood_donor_site
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5001>. Keep the terminal running while you use the site. User accounts and donor profiles are stored in `instance\donors.sqlite3`; the ZIP excludes local database files and creates a fresh database on first run.

The shared backend entry point can also serve the same website and database on port `5002`. Open a second PowerShell terminal at the extracted project root:

```powershell
cd .\backend\blood_donor
$env:BLOOD_DONOR_PORT = "5002"
python server.py
```

Open <http://127.0.0.1:5002>. Both entry points use the same donor-site application and database.

## Accounts and privacy

- Patients and donors can create accounts at `/signup` and sign in at `/login`.
- Donor contact details are excluded from search unless the donor opts in. Signed-in members can see contact information for listed donors. Donors can turn listing off in **My account**.
- Admin accounts cannot be created through public signup. To provision one, set both `BLOOD_DONOR_ADMIN_EMAIL` and `BLOOD_DONOR_ADMIN_PASSWORD` before starting the app. Use a password of at least 12 characters. The password is stored as a one-way hash.
- Set a stable `BLOOD_DONOR_SECRET_KEY` for deployments where sessions must survive restarts. Do not publish this value.
- The hospital list is the 54 locations supplied for this project. The app does not have a verified blood-stock feed: inventory, opening hours, and donor acceptance must be confirmed directly with each facility.
- The nearby search requests browser location only after the user presses **Use my location**. Coordinates are not saved or sent to the Flask app; if the user proceeds, the browser opens Google Maps with those coordinates.

To access it from another device on the same Wi-Fi, set `BLOOD_DONOR_HOST` to `0.0.0.0` before starting and use this computer's Wi-Fi IP with port `5001`. Windows Firewall may need to allow Python on the private network.

Run the tests from `blood_donor_site` with `python -m unittest discover -s tests -v`.

This is a demo, not a medical service. Registration does not confirm donor eligibility or current blood availability; refer to a licensed donation center. Do not expose this prototype to the public internet without appropriate privacy, security, and data-retention measures.
