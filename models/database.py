from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
import bcrypt

db = SQLAlchemy()


# one user table handles both admins and employees
# admins have employee_id = None
# employees have employee_id pointing to their employee record
class User(db.Model):
    __tablename__ = "users"

    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(50), unique=True, nullable=False, index=True)
    email         = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role          = db.Column(
        db.Enum("super_admin", "admin", "employee", name="user_role"),
        default="employee",
        nullable=False,
    )
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    is_active   = db.Column(db.Boolean, default=True)
    last_login  = db.Column(db.DateTime)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    employee = db.relationship("Employee", back_populates="user", uselist=False)

    def set_password(self, password: str):
        self.password_hash = bcrypt.hashpw(
            password.encode(), bcrypt.gensalt()
        ).decode()

    def check_password(self, password: str) -> bool:
        return bcrypt.checkpw(password.encode(), self.password_hash.encode())

    @property
    def is_admin(self):
        return self.role in ("super_admin", "admin")

    def to_dict(self):
        return {
            "id":          self.id,
            "username":    self.username,
            "email":       self.email,
            "role":        self.role,
            "is_active":   self.is_active,
            "employee_id": self.employee_id,
            "last_login":  self.last_login.isoformat() if self.last_login else None,
        }


# stores basic info about each staff member
class Employee(db.Model):
    __tablename__ = "employees"

    id           = db.Column(db.Integer, primary_key=True)
    employee_id  = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name         = db.Column(db.String(100), nullable=False)
    email        = db.Column(db.String(120), unique=True, nullable=False)
    department   = db.Column(db.String(80), nullable=False, default="General")
    designation  = db.Column(db.String(80), nullable=False, default="Employee")
    phone        = db.Column(db.String(20))
    face_encoded = db.Column(db.Boolean, default=False)
    is_active    = db.Column(db.Boolean, default=True)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at   = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user               = db.relationship("User", back_populates="employee", uselist=False)
    attendance_records = db.relationship("AttendanceRecord", backref="employee", lazy="dynamic")
    face_encodings     = db.relationship("FaceEncoding", backref="employee",
                                          lazy="dynamic", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id":           self.id,
            "employee_id":  self.employee_id,
            "name":         self.name,
            "email":        self.email,
            "department":   self.department,
            "designation":  self.designation,
            "phone":        self.phone,
            "face_encoded": self.face_encoded,
            "is_active":    self.is_active,
            "has_login":    self.user is not None,
            "created_at":   self.created_at.isoformat(),
        }


# face encodings stored in neon db — no files needed on disk
class FaceEncoding(db.Model):
    __tablename__ = "face_encodings"

    id          = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False, index=True)
    encoding    = db.Column(db.LargeBinary, nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)


# one row = one day of attendance for one employee
class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"

    id          = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    date        = db.Column(db.Date, nullable=False, default=date.today, index=True)
    check_in    = db.Column(db.DateTime)
    check_out   = db.Column(db.DateTime)
    status      = db.Column(
        db.Enum("present", "absent", "late", "half_day", "on_leave",
                name="attendance_status"),
        default="present",
    )
    confidence  = db.Column(db.Float)
    ip_address  = db.Column(db.String(45))
    notes       = db.Column(db.Text)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.Index("ix_att_emp_date", "employee_id", "date"),
    )

    @property
    def work_hours(self):
        if self.check_in and self.check_out:
            return round((self.check_out - self.check_in).total_seconds() / 3600, 2)
        return None

    def to_dict(self):
        return {
            "id":            self.id,
            "employee_id":   self.employee.employee_id if self.employee else None,
            "employee_name": self.employee.name if self.employee else None,
            "department":    self.employee.department if self.employee else None,
            "date":          self.date.isoformat(),
            "check_in":      self.check_in.isoformat() if self.check_in else None,
            "check_out":     self.check_out.isoformat() if self.check_out else None,
            "status":        self.status,
            "work_hours":    self.work_hours,
            "confidence":    self.confidence,
            "notes":         self.notes,
        }


# logs every recognition attempt — useful for auditing
class RecognitionLog(db.Model):
    __tablename__ = "recognition_logs"

    id          = db.Column(db.Integer, primary_key=True)
    timestamp   = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    recognized  = db.Column(db.Boolean, default=False)
    confidence  = db.Column(db.Float)
    action      = db.Column(db.String(20))
    ip_address  = db.Column(db.String(45))

    employee = db.relationship("Employee", backref="recognition_logs")

    def to_dict(self):
        return {
            "id":            self.id,
            "timestamp":     self.timestamp.isoformat(),
            "employee_name": self.employee.name if self.employee else "Unknown",
            "recognized":    self.recognized,
            "confidence":    self.confidence,
            "action":        self.action,
        }
