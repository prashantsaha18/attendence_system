import pytest
from app import create_app
from models.database import db, User, Employee


@pytest.fixture(scope="module")
def client():
    app = create_app("testing")
    with app.test_client() as c:
        with app.app_context():
            db.create_all()
            _seed()
        yield c


def _seed():
    # create admin
    admin = User(username="admin", email="admin@test.com", role="super_admin")
    admin.set_password("Admin@1234")
    db.session.add(admin)

    # create employee record
    emp = Employee(
        employee_id="EMP001", name="Test User",
        email="emp@test.com", department="Engineering", designation="Dev"
    )
    db.session.add(emp)
    db.session.flush()

    # create employee login
    emp_user = User(
        username="testemployee", email="empuser@test.com",
        role="employee", employee_id=emp.id
    )
    emp_user.set_password("Emp@1234")
    db.session.add(emp_user)
    db.session.commit()


def admin_token(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@1234"})
    return r.get_json()["access_token"]


def emp_token(client):
    r = client.post("/api/auth/login", json={"username": "testemployee", "password": "Emp@1234"})
    return r.get_json()["access_token"]


# ── setup endpoint ─────────────────────────────────────────────────
class TestSetup:
    def test_setup_status_after_seed(self, client):
        # after seeding there is already an admin so needs_setup = false
        r = client.get("/api/auth/setup-status")
        assert r.status_code == 200
        assert r.get_json()["needs_setup"] == False

    def test_setup_blocked_when_admin_exists(self, client):
        r = client.post("/api/auth/setup", json={
            "username": "admin2", "email": "a2@test.com", "password": "Admin@1234"
        })
        assert r.status_code == 403


# ── auth ───────────────────────────────────────────────────────────
class TestAuth:
    def test_admin_login_ok(self, client):
        r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@1234"})
        assert r.status_code == 200
        assert "access_token" in r.get_json()

    def test_employee_login_ok(self, client):
        r = client.post("/api/auth/login", json={"username": "testemployee", "password": "Emp@1234"})
        assert r.status_code == 200
        assert "access_token" in r.get_json()

    def test_wrong_password(self, client):
        r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        assert r.status_code == 401

    def test_me_admin(self, client):
        t = admin_token(client)
        r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert r.get_json()["role"] == "super_admin"

    def test_me_employee(self, client):
        t = emp_token(client)
        r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert r.get_json()["role"] == "employee"


# ── employees (admin only) ─────────────────────────────────────────
class TestEmployees:
    def test_list_as_admin(self, client):
        t = admin_token(client)
        r = client.get("/api/employees/", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert "employees" in r.get_json()

    def test_list_blocked_for_employee(self, client):
        t = emp_token(client)
        r = client.get("/api/employees/", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 403

    def test_create_employee(self, client):
        t = admin_token(client)
        r = client.post("/api/employees/",
                        json={"employee_id": "EMP002", "name": "Jane Doe", "email": "jane@test.com"},
                        headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 201

    def test_duplicate_employee_id(self, client):
        t = admin_token(client)
        r = client.post("/api/employees/",
                        json={"employee_id": "EMP001", "name": "Dup", "email": "dup@test.com"},
                        headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 409

    def test_update_employee(self, client):
        t = admin_token(client)
        emp = Employee.query.filter_by(employee_id="EMP001").first()
        r = client.put(f"/api/employees/{emp.id}",
                       json={"department": "Product"},
                       headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200


# ── employee login creation ────────────────────────────────────────
class TestEmployeeLogin:
    def test_create_login_as_admin(self, client):
        t = admin_token(client)
        # EMP002 has no login yet
        r = client.post("/api/auth/create-employee-login",
                        json={"employee_id": "EMP002", "username": "janedoe", "password": "Jane@123"},
                        headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 201

    def test_create_login_blocked_for_employee(self, client):
        t = emp_token(client)
        r = client.post("/api/auth/create-employee-login",
                        json={"employee_id": "EMP001", "username": "x", "password": "y"},
                        headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 403

    def test_reset_password_as_admin(self, client):
        t = admin_token(client)
        r = client.post("/api/auth/reset-password",
                        json={"username": "testemployee", "new_password": "NewPass@123"},
                        headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200


# ── employee self-service (/api/me) ────────────────────────────────
class TestMe:
    def test_today(self, client):
        t = emp_token(client)
        r = client.get("/api/me/today", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert "date" in r.get_json()

    def test_stats(self, client):
        t = emp_token(client)
        r = client.get("/api/me/stats", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert "attendance_rate" in r.get_json()

    def test_week(self, client):
        t = emp_token(client)
        r = client.get("/api/me/week", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert len(r.get_json()["week"]) == 7

    def test_attendance_history(self, client):
        t = emp_token(client)
        r = client.get("/api/me/attendance?days=30", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200

    def test_profile(self, client):
        t = emp_token(client)
        r = client.get("/api/me/profile", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200

    def test_admin_blocked_from_me(self, client):
        # admin has no employee record linked so /me/today returns 403
        t = admin_token(client)
        r = client.get("/api/me/today", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 403


# ── attendance (admin only) ────────────────────────────────────────
class TestAttendance:
    def test_summary_as_admin(self, client):
        t = admin_token(client)
        r = client.get("/api/attendance/summary", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert "attendance_rate" in r.get_json()

    def test_summary_blocked_for_employee(self, client):
        t = emp_token(client)
        r = client.get("/api/attendance/summary", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 403

    def test_today_records(self, client):
        t = admin_token(client)
        r = client.get("/api/attendance/today", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200

    def test_manual_entry(self, client):
        t = admin_token(client)
        r = client.post("/api/attendance/manual",
                        json={"employee_id": "EMP001", "status": "present"},
                        headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200

    def test_week_summary(self, client):
        t = admin_token(client)
        r = client.get("/api/attendance/summary/week", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200
        assert len(r.get_json()["week"]) == 7

    def test_stats(self, client):
        t = admin_token(client)
        r = client.get("/api/attendance/stats", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200


# ── recognition ────────────────────────────────────────────────────
class TestRecognition:
    def test_status_public(self, client):
        r = client.get("/api/recognize/status")
        assert r.status_code == 200
        assert "face_recognition_available" in r.get_json()

    def test_recognize_no_image(self, client):
        r = client.post("/api/recognize/", json={})
        assert r.status_code == 400

    def test_logs_blocked_for_employee(self, client):
        t = emp_token(client)
        r = client.get("/api/recognize/logs", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 403

    def test_logs_as_admin(self, client):
        t = admin_token(client)
        r = client.get("/api/recognize/logs", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 200


# ── health ─────────────────────────────────────────────────────────
class TestHealth:
    def test_health(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.get_json()["status"] == "ok"
