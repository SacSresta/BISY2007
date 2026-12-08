"""SQLAlchemy models for the local access-control prototype."""

from datetime import UTC, datetime

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utc_now() -> datetime:
    return datetime.now(UTC)


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(200), nullable=False, default="")
    security_level = db.Column(db.Integer, nullable=False)
    employees = db.relationship("Employee", back_populates="role")


class Employee(db.Model):
    __tablename__ = "employees"

    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    department = db.Column(db.String(100), nullable=False)
    last_login = db.Column(db.DateTime(timezone=True))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    role = db.relationship("Role", back_populates="employees")
    biometric = db.relationship(
        "BiometricData", back_populates="employee", uselist=False,
        cascade="all, delete-orphan"
    )
    authentication_logs = db.relationship(
        "AuthenticationLog", back_populates="employee", cascade="all, delete-orphan"
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class BiometricData(db.Model):
    __tablename__ = "biometric_templates"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer, db.ForeignKey("employees.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    face_template = db.Column(db.LargeBinary, nullable=False)
    algorithm_version = db.Column(db.String(40), nullable=False)
    consent_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    employee = db.relationship("Employee", back_populates="biometric")


class AuthenticationLog(db.Model):
    __tablename__ = "authentication_logs"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer, db.ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )
    attempt_timestamp = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
    result = db.Column(db.String(12), nullable=False)
    match_distance = db.Column(db.Float)
    failure_reason = db.Column(db.String(120))
    device_label = db.Column(db.String(80), nullable=False, default="Local camera demo")
    processing_time_ms = db.Column(db.Integer, nullable=False)

    employee = db.relationship("Employee", back_populates="authentication_logs")
