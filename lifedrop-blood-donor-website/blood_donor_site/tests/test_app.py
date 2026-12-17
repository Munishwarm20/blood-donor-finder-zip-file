import tempfile
import unittest
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

import app as donor_app


class DonorWebsiteTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.original_database = donor_app.app.config["DATABASE_PATH"]
        donor_app.app.config["DATABASE_PATH"] = (
            Path(self.temp_directory.name) / "test.sqlite3"
        )
        donor_app.initialize_database()
        self.client = donor_app.app.test_client()

    def tearDown(self):
        donor_app.app.config["DATABASE_PATH"] = self.original_database
        self.temp_directory.cleanup()

    def csrf_token(self):
        self.client.get("/")
        with self.client.session_transaction() as browser_session:
            return browser_session["csrf_token"]

    def signup_donor(self, email="donor@example.com", listed="yes"):
        token = self.csrf_token()
        return self.client.post(
            "/signup",
            data={
                "csrf_token": token,
                "name": "Alex Donor",
                "email": email,
                "password": "secure-password-123",
                "role": "donor",
                "phone": "+1 555 123 4567",
                "city": "Chennai",
                "blood_group": "O+",
                "contact_consent": "yes",
                "directory_opt_in": listed,
            },
        )

    def signup_patient(self, email="patient@example.com"):
        return self.client.post(
            "/signup",
            data={
                "csrf_token": self.csrf_token(),
                "name": "Pat Patient",
                "email": email,
                "password": "secure-password-123",
                "role": "patient",
            },
        )

    def sign_in(self, email="patient@example.com"):
        return self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token(),
                "email": email,
                "password": "secure-password-123",
            },
        )

    def test_home_login_and_health(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"LifeDrop", page.data)
        self.assertIn(b"Blood centres and hospitals", page.data)
        self.assertEqual(
            self.client.get("/health").get_json()["status"], "running"
        )
        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(self.client.get("/signup?role=donor").status_code, 200)
        asset = self.client.get("/static/style.css")
        self.assertEqual(asset.status_code, 200)
        asset.close()

    def test_health_reports_database_unavailability(self):
        donor_app.app.config["DATABASE_PATH"] = Path(self.temp_directory.name)
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["status"], "unavailable")

    def test_admin_can_open_dashboard_and_patient_cannot(self):
        with donor_app.connect_database() as connection:
            connection.execute(
                """
                INSERT INTO users (name, email, password_hash, role)
                VALUES (?, ?, ?, 'admin')
                """,
                (
                    "Administrator",
                    "admin@example.com",
                    generate_password_hash("admin-password-123"),
                ),
            )
        response = self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token(),
                "email": "admin@example.com",
                "password": "admin-password-123",
            },
        )
        self.assertEqual(response.status_code, 302)
        dashboard = self.client.get("/admin")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Directory overview", dashboard.data)
        response = self.client.post(
            "/logout",
            data={"csrf_token": self.csrf_token()},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_home_donor_registration_creates_an_account(self):
        response = self.client.post(
            "/register",
            data={
                "csrf_token": self.csrf_token(),
                "name": "Alex Donor",
                "email": "register@example.com",
                "password": "secure-password-123",
                "phone": "+1 555 123 4567",
                "city": "Chennai",
                "blood_group": "O+",
                "contact_consent": "yes",
                "directory_opt_in": "yes",
            },
        )
        self.assertEqual(response.status_code, 302)
        with donor_app.connect_database() as connection:
            donor = connection.execute(
                """
                SELECT users.role, donor_profiles.listed
                FROM users JOIN donor_profiles ON donor_profiles.user_id = users.id
                WHERE users.email = ?
                """,
                ("register@example.com",),
            ).fetchone()
        self.assertEqual(donor["role"], "donor")
        self.assertEqual(donor["listed"], 1)

    def test_donor_can_opt_in_and_signed_in_patient_can_find_contact(self):
        response = self.signup_donor()
        self.assertEqual(response.status_code, 302)
        with donor_app.connect_database() as connection:
            donor = connection.execute(
                """
                SELECT users.password_hash, donor_profiles.listed
                FROM users JOIN donor_profiles ON donor_profiles.user_id = users.id
                WHERE users.email = ?
                """,
                ("donor@example.com",),
            ).fetchone()
        self.assertTrue(check_password_hash(donor["password_hash"], "secure-password-123"))
        self.assertEqual(donor["listed"], 1)

        self.signup_patient()
        self.sign_in()
        directory = self.client.get("/donors?city=Chennai&blood_group=O%2B")
        self.assertEqual(directory.status_code, 200)
        self.assertIn(b"Alex Donor", directory.data)
        self.assertIn(b"+1 555 123 4567", directory.data)

    def test_donor_who_does_not_opt_in_is_not_listed(self):
        self.signup_donor(listed="")
        self.signup_patient()
        self.sign_in()
        directory = self.client.get("/donors")
        self.assertEqual(directory.status_code, 200)
        self.assertNotIn(b"Alex Donor", directory.data)
        self.assertNotIn(b"+1 555 123 4567", directory.data)

    def test_directory_requires_login_and_invalid_accounts_are_rejected(self):
        self.assertEqual(self.client.get("/donors").status_code, 302)
        response = self.client.post(
            "/signup",
            data={
                "csrf_token": self.csrf_token(),
                "name": "Short Pass",
                "email": "short@example.com",
                "password": "short",
                "role": "patient",
            },
        )
        self.assertEqual(response.status_code, 302)
        with donor_app.connect_database() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM users WHERE email = ?",
                ("short@example.com",),
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_donor_can_remove_their_listing(self):
        self.signup_donor()
        self.sign_in("donor@example.com")
        self.assertEqual(self.client.get("/account").status_code, 200)
        response = self.client.post(
            "/account",
            data={
                "csrf_token": self.csrf_token(),
                "phone": "+1 555 123 4567",
                "city": "Chennai",
                "blood_group": "O+",
            },
        )
        self.assertEqual(response.status_code, 302)
        with donor_app.connect_database() as connection:
            listed = connection.execute(
                """
                SELECT listed FROM donor_profiles
                JOIN users ON users.id = donor_profiles.user_id
                WHERE users.email = ?
                """,
                ("donor@example.com",),
            ).fetchone()[0]
        self.assertEqual(listed, 0)

    def test_hospital_directory_filters_district_and_marks_stock_unverified(self):
        self.assertEqual(len(donor_app.HOSPITAL_DIRECTORY), 54)
        page = self.client.get("/hospitals?district=Chennai")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Government Stanley Hospital", page.data)
        self.assertIn(b"contact facility to confirm", page.data)
        self.assertNotIn(b"Government Head Quarters Hospital", page.data)

    def test_patient_cannot_access_admin_page(self):
        self.signup_patient()
        self.sign_in()
        self.assertEqual(self.client.get("/admin").status_code, 403)

    def test_login_redirect_accepts_only_local_paths(self):
        self.assertEqual(donor_app.safe_next_url("/donors"), "/donors")
        self.assertEqual(donor_app.safe_next_url("//example.com"), "/")
        self.assertEqual(donor_app.safe_next_url("/\\example.com"), "/")


if __name__ == "__main__":
    unittest.main()
