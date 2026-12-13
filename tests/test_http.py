import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMP_ROOT = tempfile.TemporaryDirectory()
os.environ["URS_DB_PATH"] = str(Path(TEMP_ROOT.name) / "http-tests.db")
os.environ["SECRET_KEY"] = "http-test-secret"

import sys
sys.path.insert(0, str(PROJECT_ROOT / "source"))
from app import app
from db import get_db_connection, init_database


class HttpSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db_path = os.environ["URS_DB_PATH"]
        conn = get_db_connection(cls.db_path)
        init_database(conn=conn)
        conn.close()
        app.config.update(TESTING=True)

    def setUp(self):
        self.client = app.test_client()

    def csrf(self):
        response = self.client.get("/login")
        match = re.search(r'name="csrf" value="([^"]+)"', response.get_data(as_text=True))
        self.assertIsNotNone(match)
        return match.group(1)

    def login(self, username):
        response = self.client.post(
            "/login",
            data={"csrf": self.csrf(), "username": username, "password": "password"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)

    def dashboard_csrf(self):
        page = self.client.get("/dashboard").get_data(as_text=True)
        return page.split('name="csrf" value="')[1].split('"')[0]

    def test_admin_can_assign_and_remove_role_over_http(self):
        self.login("admin1")
        csrf = self.dashboard_csrf()
        response = self.client.post(
            "/admin/user/5/role/assign",
            data={"csrf": csrf, "role_id": "4"},
        )
        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(self.db_path)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM user_roles WHERE user_id=5 AND role_id=4").fetchone()[0], 1)
        conn.close()

        response = self.client.post(
            "/admin/user/5/role/remove",
            data={"csrf": self.dashboard_csrf(), "role_id": "4"},
        )
        self.assertEqual(response.status_code, 302)

    def test_non_admin_cannot_assign_role_over_http(self):
        self.login("student_phong")
        response = self.client.post(
            "/admin/user/5/role/assign",
            data={"csrf": self.dashboard_csrf(), "role_id": "4"},
        )
        self.assertEqual(response.status_code, 403)

    def test_lecturer_dashboard_excludes_unassigned_course(self):
        self.login("lecturer_tu")
        response = self.client.get("/dashboard")
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("504070", body)
        self.assertIn("503045", body)
        self.assertNotIn("502030", body)

    def test_grade_update_persists_total_and_letter_grade(self):
        self.login("lecturer_tu")
        response = self.client.post(
            "/grade/1",
            data={"csrf": self.dashboard_csrf(), "score": "9.5"},
        )
        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(self.db_path)
        row = conn.execute("SELECT midterm_score, final_score, total_score, letter_grade FROM grades WHERE enrollment_id=1").fetchone()
        conn.close()
        self.assertEqual(row, (8.5, 9.5, 9.0, "A"))

    def test_logout_invalidates_session_over_http(self):
        self.login("student_phong")
        response = self.client.post("/logout", data={"csrf": self.dashboard_csrf()})
        self.assertEqual(response.status_code, 302)
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_post_without_csrf_token_is_rejected(self):
        self.login("student_phong")
        response = self.client.post("/profile/1", data={"phone": "0900000000", "address": "X"})
        self.assertEqual(response.status_code, 400)

    def test_student_cannot_update_other_student_profile_over_http(self):
        self.login("student_phong")
        response = self.client.post(
            "/profile/2",
            data={"csrf": self.dashboard_csrf(), "phone": "0900000000", "address": "Hacked"},
        )
        self.assertEqual(response.status_code, 403)
        conn = sqlite3.connect(self.db_path)
        address = conn.execute("SELECT address FROM student_profiles WHERE id=2").fetchone()[0]
        conn.close()
        self.assertNotEqual(address, "Hacked")

    def test_registrar_cannot_modify_grade_over_http(self):
        self.login("registrar1")
        response = self.client.post(
            "/grade/1",
            data={"csrf": self.dashboard_csrf(), "score": "10"},
        )
        self.assertEqual(response.status_code, 403)
        conn = sqlite3.connect(self.db_path)
        score = conn.execute("SELECT final_score FROM grades WHERE enrollment_id=1").fetchone()[0]
        conn.close()
        self.assertNotEqual(score, 10)

    def test_lecturer_cannot_modify_unassigned_course_grade_over_http(self):
        self.login("lecturer_tu")
        response = self.client.post(
            "/grade/2",
            data={"csrf": self.dashboard_csrf(), "score": "10"},
        )
        self.assertEqual(response.status_code, 403)
        conn = sqlite3.connect(self.db_path)
        score = conn.execute("SELECT final_score FROM grades WHERE enrollment_id=2").fetchone()[0]
        conn.close()
        self.assertNotEqual(score, 10)

    def test_auditor_can_read_audit_log_but_cannot_write(self):
        self.login("auditor1")
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Audit trail", response.get_data(as_text=True))
        response = self.client.post(
            "/profile/1",
            data={"csrf": self.dashboard_csrf(), "phone": "0900000000", "address": "AuditorWrite"},
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_user_with_hashed_password(self):
        self.login("admin1")
        response = self.client.post(
            "/admin/user/create",
            data={
                "csrf": self.dashboard_csrf(),
                "username": "new_student",
                "full_name": "New Student",
                "email": "new_student@tdtu.edu.vn",
                "password": "Str0ng-Passw0rd-2026",
                "role_id": "1",
            },
        )
        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(self.db_path)
        row = conn.execute("SELECT password_hash, is_active FROM users WHERE username='new_student'").fetchone()
        roles = conn.execute("SELECT COUNT(*) FROM user_roles ur JOIN users u ON u.id=ur.user_id WHERE u.username='new_student'").fetchone()[0]
        conn.close()
        self.assertIsNotNone(row)
        self.assertTrue(row[0].startswith("$2"))
        self.assertNotIn("Str0ng-Passw0rd-2026", row[0])
        self.assertEqual(row[1], 1)
        self.assertEqual(roles, 1)

    def test_admin_cannot_create_user_with_weak_password(self):
        self.login("admin1")
        response = self.client.post(
            "/admin/user/create",
            data={
                "csrf": self.dashboard_csrf(),
                "username": "weak_user",
                "full_name": "Weak User",
                "email": "weak_user@tdtu.edu.vn",
                "password": "short",
                "role_id": "1",
            },
        )
        self.assertEqual(response.status_code, 400)
        conn = sqlite3.connect(self.db_path)
        count = conn.execute("SELECT COUNT(*) FROM users WHERE username='weak_user'").fetchone()[0]
        conn.close()
        self.assertEqual(count, 0)

    def test_non_admin_cannot_create_user_over_http(self):
        self.login("registrar1")
        response = self.client.post(
            "/admin/user/create",
            data={
                "csrf": self.dashboard_csrf(),
                "username": "sneaky_user",
                "full_name": "Sneaky User",
                "email": "sneaky_user@tdtu.edu.vn",
                "password": "Str0ng-Passw0rd-2026",
                "role_id": "1",
            },
        )
        self.assertEqual(response.status_code, 403)
        conn = sqlite3.connect(self.db_path)
        count = conn.execute("SELECT COUNT(*) FROM users WHERE username='sneaky_user'").fetchone()[0]
        conn.close()
        self.assertEqual(count, 0)

    def test_admin_role_change_is_written_to_audit_log(self):
        self.login("admin1")
        self.client.post(
            "/admin/user/5/role/assign",
            data={"csrf": self.dashboard_csrf(), "role_id": "4"},
        )
        conn = sqlite3.connect(self.db_path)
        row = conn.execute("SELECT event_type, result FROM audit_logs WHERE event_type='ROLE_ASSIGNED' ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], "SUCCESS")

    def test_audit_log_tampering_is_blocked_over_http(self):
        self.login("admin1")
        conn = sqlite3.connect(self.db_path)
        result = None
        try:
            conn.execute("UPDATE audit_logs SET result='SUCCESS' WHERE id=1")
        except sqlite3.Error as exc:
            result = str(exc)
        conn.rollback()
        conn.close()
        self.assertIsNotNone(result)
        self.assertIn("append-only", result)


if __name__ == "__main__":
    unittest.main()
