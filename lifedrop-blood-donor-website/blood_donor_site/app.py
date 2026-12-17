import hmac
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from urllib.parse import quote_plus

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix


BASE_DIR = Path(__file__).resolve().parent
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production" or os.environ.get("RENDER", "").lower() == "true"
SECRET_KEY = os.environ.get("BLOOD_DONOR_SECRET_KEY")
if IS_PRODUCTION and not SECRET_KEY:
    raise RuntimeError("BLOOD_DONOR_SECRET_KEY must be configured in production.")
if not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(32)

app = Flask(
    __name__,
    static_folder=str(BASE_DIR / "static"),
    template_folder=str(BASE_DIR / "templates"),
)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    DATABASE_PATH=Path(
        os.environ.get(
            "BLOOD_DONOR_DATABASE",
            BASE_DIR / "instance" / "donors.sqlite3",
        )
    ).expanduser(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
    PREFERRED_URL_SCHEME="https" if IS_PRODUCTION else "http",
    MAX_CONTENT_LENGTH=16 * 1024,
)
if IS_PRODUCTION:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
PHONE_PATTERN = re.compile(r"^[0-9+().\-\s]{7,24}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]{1,100}@[^@\s]{1,190}\.[^@\s]{2,}$")

HOSPITALS = (
    ("Ariyalur", "Government Head Quarters Hospital", "Ariyalur"),
    ("Chengalpattu", "Chettinad Hospital Blood Centre", "Kelambakkam"),
    ("Chennai", "Government Stanley Hospital", "Old Washermanpet"),
    ("Chennai", "Government Rajiv Gandhi Hospital", "Park Town"),
    ("Chennai", "Government Kilpauk Medical College Hospital", "Kilpauk"),
    ("Chennai", "VHS Blood Centre", "Taramani"),
    ("Chennai", "Red Cross Blood Bank", "Egmore"),
    ("Coimbatore", "Coimbatore Medical College Hospital", "Trichy Road"),
    ("Coimbatore", "PSG Hospital Blood Bank", "Peelamedu"),
    ("Coimbatore", "KMCH Blood Bank", "Avinashi Road"),
    ("Cuddalore", "Government Headquarters Hospital", "Cuddalore"),
    ("Cuddalore", "Government Hospital", "Chidambaram"),
    ("Dharmapuri", "Government Medical College Hospital", "Dharmapuri"),
    ("Dindigul", "Government Headquarters Hospital", "Dindigul"),
    ("Dindigul", "Tamilnadu Voluntary Blood Centre", "RM Colony"),
    ("Erode", "Government Headquarters Hospital", "Erode"),
    ("Erode", "Erode Blood Bank", "Patel Road"),
    ("Kallakurichi", "Government Headquarters Hospital", "Kallakurichi"),
    ("Kancheepuram", "Government Headquarters Hospital", "Kancheepuram"),
    ("Kanniyakumari", "Kanyakumari Medical College Hospital", "Asaripallam"),
    ("Karur", "Government Headquarters Hospital", "Karur"),
    ("Krishnagiri", "Government Headquarters Hospital", "Krishnagiri"),
    ("Krishnagiri", "Government Hospital", "Hosur"),
    ("Madurai", "Government Rajaji Hospital", "Madurai"),
    ("Madurai", "Meenakshi Mission Hospital", "Melur Road"),
    ("Mayiladuthurai", "Government Periyar Hospital", "Mayiladuthurai"),
    ("Nagapattinam", "Government Headquarters Hospital", "Nagapattinam"),
    ("Namakkal", "Government Headquarters Hospital", "Namakkal"),
    ("Namakkal", "Government Hospital", "Rasipuram"),
    ("Perambalur", "Government Headquarters Hospital", "Perambalur"),
    ("Pudukkottai", "Government Medical College Hospital", "Pudukkottai"),
    ("Ramanathapuram", "Government Headquarters Hospital", "Ramanathapuram"),
    ("Ranipet", "Government Headquarters Hospital", "Walajapet"),
    ("Salem", "Government Mohan Kumaramangalam Medical College Hospital", "Salem"),
    ("Salem", "Salem Blood Bank", "Tamil Sangam Road"),
    ("Sivaganga", "Government Medical College Hospital", "Sivaganga"),
    ("Tenkasi", "Government Headquarters Hospital", "Tenkasi"),
    ("Thanjavur", "Thanjavur Medical College Hospital", "Thanjavur"),
    ("Theni", "Government Theni Medical College Hospital", "Theni"),
    ("The Nilgiris", "Government Hospital", "Coonoor"),
    ("The Nilgiris", "Government Hospital", "Gudalur"),
    ("Thoothukudi", "Government Medical College Hospital", "Thoothukudi"),
    ("Tiruchirappalli", "KAP Viswanatham Government Medical College Hospital", "Trichy"),
    ("Tiruchirappalli", "Victory Blood Bank", "Woraiyur"),
    ("Tirunelveli", "Tirunelveli Medical College Hospital", "Tirunelveli"),
    ("Tiruppur", "Government Headquarters Hospital", "Tiruppur"),
    ("Tiruppur", "Government Hospital", "Dharapuram"),
    ("Tiruvallur", "Government Hospital", "Tiruvallur"),
    ("Tiruvannamalai", "Government Medical College Hospital", "Tiruvannamalai"),
    ("Tiruvarur", "Government Medical College Hospital", "Tiruvarur"),
    ("Vellore", "Government Vellore Medical College Hospital", "Adukkamparai"),
    ("Viluppuram", "Government Medical College Hospital", "Mundiyampakkam"),
    ("Virudhunagar", "Government Hospital", "Aruppukottai"),
    ("Virudhunagar", "Government Hospital", "Rajapalayam"),
)
HOSPITAL_DIRECTORY = tuple(
    {
        "district": district,
        "name": name,
        "location": location,
        "maps_url": "https://www.google.com/maps/search/?api=1&query="
        + quote_plus(f"{name}, {location}, {district}, Tamil Nadu, India"),
    }
    for district, name, location in HOSPITALS
)


@contextmanager
def connect_database():
    database_path = Path(app.config["DATABASE_PATH"])
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(database_path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
    except Exception:
        connection.rollback()
        raise
    else:
        connection.commit()
    finally:
        connection.close()


def initialize_database():
    with connect_database() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS donor_registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                city TEXT NOT NULL,
                blood_group TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('patient', 'donor', 'admin')),
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS donor_profiles (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                phone TEXT NOT NULL,
                city TEXT NOT NULL,
                blood_group TEXT NOT NULL,
                listed INTEGER NOT NULL DEFAULT 0 CHECK (listed IN (0, 1)),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS donor_profiles_search "
            "ON donor_profiles(listed, blood_group, city)"
        )

    admin_email = os.environ.get("BLOOD_DONOR_ADMIN_EMAIL", "").strip().lower()
    admin_password = os.environ.get("BLOOD_DONOR_ADMIN_PASSWORD", "")
    if bool(admin_email) != bool(admin_password):
        raise RuntimeError(
            "Set both BLOOD_DONOR_ADMIN_EMAIL and BLOOD_DONOR_ADMIN_PASSWORD "
            "to provision an administrator."
        )
    if admin_email:
        if not EMAIL_PATTERN.fullmatch(admin_email) or len(admin_password) < 12:
            raise RuntimeError("The admin email is invalid or the password is shorter than 12 characters.")
        with connect_database() as connection:
            existing = connection.execute(
                "SELECT role FROM users WHERE email = ?", (admin_email,)
            ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
                    (
                        "Administrator",
                        admin_email,
                        generate_password_hash(admin_password),
                    ),
                )
            elif existing["role"] != "admin":
                raise RuntimeError("The configured admin email already belongs to a non-admin account.")


initialize_database()


@app.before_request
def load_request_user():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        with connect_database() as connection:
            g.user = connection.execute(
                "SELECT id, name, email, role FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        if g.user is None:
            session.clear()
    session.setdefault("csrf_token", secrets.token_urlsafe(32))


@app.context_processor
def inject_template_user():
    return {"current_user": g.get("user")}


def valid_csrf_token():
    submitted = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    return bool(expected) and hmac.compare_digest(submitted, expected)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)

    return wrapped


def safe_next_url(value):
    if (
        value
        and value.startswith("/")
        and not value.startswith("//")
        and "\\" not in value
    ):
        return value
    return "/"


def create_account(name, email, password, role, donor_data=None):
    name = name.strip()
    email = email.strip().lower()
    if not 2 <= len(name) <= 80:
        return "Enter a name between 2 and 80 characters."
    if not EMAIL_PATTERN.fullmatch(email):
        return "Enter a valid email address."
    if len(password) < 10:
        return "Use a password with at least 10 characters."
    if role not in ("patient", "donor"):
        return "Choose a valid account type."
    if role == "donor":
        if donor_data is None:
            return "Donor profile details are required."
        phone = donor_data["phone"].strip()
        city = donor_data["city"].strip()
        blood_group = donor_data["blood_group"]
        if not PHONE_PATTERN.fullmatch(phone):
            return "Enter a valid phone number (7–24 characters)."
        if not 2 <= len(city) <= 100:
            return "Enter a city or district between 2 and 100 characters."
        if blood_group not in BLOOD_GROUPS:
            return "Choose a valid blood group."
        if not donor_data["consent"]:
            return "Confirm that signed-in patients may see your contact details if you opt in."

    try:
        with connect_database() as connection:
            cursor = connection.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                (name, email, generate_password_hash(password), role),
            )
            if role == "donor" and donor_data is not None:
                connection.execute(
                    """
                    INSERT INTO donor_profiles (user_id, phone, city, blood_group, listed)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        cursor.lastrowid,
                        donor_data["phone"].strip(),
                        donor_data["city"].strip(),
                        donor_data["blood_group"],
                        int(donor_data["listed"]),
                    ),
                )
    except sqlite3.IntegrityError:
        return "An account with that email already exists."
    return None


def donor_data_from_form():
    return {
        "phone": request.form.get("phone", ""),
        "city": request.form.get("city", ""),
        "blood_group": request.form.get("blood_group", ""),
        "consent": request.form.get("contact_consent") == "yes",
        "listed": request.form.get("directory_opt_in") == "yes",
    }


@app.get("/")
def home():
    return render_template("index.html", blood_groups=BLOOD_GROUPS)


@app.get("/signup")
def signup():
    role = request.args.get("role", "patient")
    if role not in ("patient", "donor"):
        role = "patient"
    return render_template("signup.html", blood_groups=BLOOD_GROUPS, selected_role=role)


@app.post("/signup")
def create_user_account():
    if not valid_csrf_token():
        flash("Your form expired. Please reload the page and try again.", "error")
        return redirect(url_for("signup"))
    role = request.form.get("role", "")
    donor_data = donor_data_from_form() if role == "donor" else None
    error = create_account(
        request.form.get("name", ""),
        request.form.get("email", ""),
        request.form.get("password", ""),
        role,
        donor_data,
    )
    if error:
        flash(error, "error")
        return redirect(url_for("signup", role=role if role in ("patient", "donor") else "patient"))
    flash("Account created. Please sign in.", "success")
    return redirect(url_for("login"))


@app.post("/register")
def register_donor():
    if not valid_csrf_token():
        flash("Your form expired. Please reload the page and try again.", "error")
        return redirect(url_for("home") + "#register")
    error = create_account(
        request.form.get("name", ""),
        request.form.get("email", ""),
        request.form.get("password", ""),
        "donor",
        donor_data_from_form(),
    )
    if error:
        flash(error, "error")
        return redirect(url_for("home") + "#register")
    flash("Donor account created. Please sign in to continue.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "GET":
        return render_template("login.html")
    if not valid_csrf_token():
        flash("Your form expired. Please reload the page and try again.", "error")
        return redirect(url_for("login"))

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    with connect_database() as connection:
        user = connection.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        flash("Email or password is incorrect.", "error")
        return redirect(url_for("login"))

    session.clear()
    session["user_id"] = user["id"]
    session["csrf_token"] = secrets.token_urlsafe(32)
    return redirect(safe_next_url(request.args.get("next")))


@app.post("/logout")
@login_required
def logout():
    if not valid_csrf_token():
        abort(400)
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("home"))


@app.route("/account", methods=("GET", "POST"))
@login_required
def account():
    if g.user["role"] != "donor":
        if request.method == "POST":
            abort(403)
        return render_template("account.html", donor=None)
    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)
        donor_data = donor_data_from_form()
        phone = donor_data["phone"].strip()
        city = donor_data["city"].strip()
        blood_group = donor_data["blood_group"]
        if not PHONE_PATTERN.fullmatch(phone):
            flash("Enter a valid phone number (7–24 characters).", "error")
        elif not 2 <= len(city) <= 100:
            flash("Enter a city or district between 2 and 100 characters.", "error")
        elif blood_group not in BLOOD_GROUPS:
            flash("Choose a valid blood group.", "error")
        elif donor_data["listed"] and not donor_data["consent"]:
            flash("Confirm contact sharing to appear in the donor directory.", "error")
        else:
            with connect_database() as connection:
                connection.execute(
                    """
                    UPDATE donor_profiles
                    SET phone = ?, city = ?, blood_group = ?, listed = ?,
                        updated_at = datetime('now', 'localtime')
                    WHERE user_id = ?
                    """,
                    (phone, city, blood_group, int(donor_data["listed"]), g.user["id"]),
                )
            flash("Your donor profile has been updated.", "success")
            return redirect(url_for("account"))
    with connect_database() as connection:
        donor = connection.execute(
            "SELECT phone, city, blood_group, listed FROM donor_profiles WHERE user_id = ?",
            (g.user["id"],),
        ).fetchone()
    return render_template("account.html", donor=donor)


@app.get("/donors")
@login_required
def donor_directory():
    blood_group = request.args.get("blood_group", "").strip()
    city = request.args.get("city", "").strip()[:100]
    if blood_group and blood_group not in BLOOD_GROUPS:
        blood_group = ""
    query = """
        SELECT users.name, users.email, donor_profiles.phone, donor_profiles.city,
               donor_profiles.blood_group
        FROM donor_profiles
        JOIN users ON users.id = donor_profiles.user_id
        WHERE donor_profiles.listed = 1
    """
    parameters = []
    if blood_group:
        query += " AND donor_profiles.blood_group = ?"
        parameters.append(blood_group)
    if city:
        query += " AND donor_profiles.city LIKE ? ESCAPE '\\'"
        escaped_city = city.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        parameters.append(f"%{escaped_city}%")
    query += " ORDER BY donor_profiles.city COLLATE NOCASE, users.name COLLATE NOCASE LIMIT 100"
    with connect_database() as connection:
        donors = connection.execute(query, parameters).fetchall()
    return render_template(
        "donors.html",
        donors=donors,
        blood_groups=BLOOD_GROUPS,
        selected_group=blood_group,
        city=city,
    )


@app.get("/hospitals")
def hospitals():
    district = request.args.get("district", "").strip()
    location_query = request.args.get("q", "").strip()[:100]
    listings = HOSPITAL_DIRECTORY
    if district:
        listings = tuple(
            item for item in listings if item["district"].casefold() == district.casefold()
        )
    if location_query:
        term = location_query.casefold()
        listings = tuple(
            item
            for item in listings
            if term in item["district"].casefold()
            or term in item["name"].casefold()
            or term in item["location"].casefold()
        )
    districts = sorted({item["district"] for item in HOSPITAL_DIRECTORY})
    return render_template(
        "hospitals.html",
        hospitals=listings,
        districts=districts,
        selected_district=district,
        search_query=location_query,
    )


@app.get("/admin")
@login_required
def admin_dashboard():
    if g.user["role"] != "admin":
        abort(403)
    with connect_database() as connection:
        counts = {
            "users": connection.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "listed_donors": connection.execute(
                "SELECT COUNT(*) FROM donor_profiles WHERE listed = 1"
            ).fetchone()[0],
        }
    counts["hospitals"] = len(HOSPITAL_DIRECTORY)
    return render_template("admin.html", counts=counts)


@app.get("/health")
def health():
    try:
        with connect_database() as connection:
            connection.execute("SELECT 1").fetchone()
    except sqlite3.Error:
        app.logger.exception("LifeDrop database health check failed.")
        return {"ok": False, "service": "LifeDrop", "status": "unavailable"}, 503
    return {"ok": True, "service": "LifeDrop", "status": "running"}


if __name__ == "__main__":
    host = os.environ.get("BLOOD_DONOR_HOST", "127.0.0.1")
    port = int(os.environ.get("BLOOD_DONOR_PORT", "5001"))
    app.run(host=host, port=port, debug=False, threaded=True)
