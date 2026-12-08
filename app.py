"""Local-first employee identity and access-control prototype."""

from __future__ import annotations

import logging
import os
import secrets
import time
from datetime import UTC, datetime
from pathlib import Path

from flask import Flask, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import func

from database import init_database
from face_matcher import FaceInputError, FaceMatcher
from models import AuthenticationLog, BiometricData, Employee, Role, db

csrf = CSRFProtect()
IMAGE_PROCESSING_ERROR = "Could not process this image. Try again with a clear, front-facing image."


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL", f"sqlite:///{Path(app.instance_path) / 'bisy2007.sqlite3'}"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        BIOMETRIC_DISTANCE_THRESHOLD=float(os.environ.get("BIOMETRIC_DISTANCE_THRESHOLD", "80")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    csrf.init_app(app)

    @app.get("/")
    def dashboard():
        today_start = datetime.now().astimezone().replace(
            hour=0, minute=0, second=0, microsecond=0
        ).astimezone(UTC)
        total_employees = Employee.query.count()
        active_employees = Employee.query.filter_by(is_active=True).count()
        today_attempts = AuthenticationLog.query.filter(
            AuthenticationLog.attempt_timestamp >= today_start
        ).count()
        total_attempts = AuthenticationLog.query.count()
        matched_attempts = AuthenticationLog.query.filter_by(result="MATCH").count()
        success_rate = round(matched_attempts * 100 / total_attempts) if total_attempts else 0
        recent_logs = AuthenticationLog.query.order_by(
            AuthenticationLog.attempt_timestamp.desc()
        ).limit(8).all()
        enrolled_count = BiometricData.query.filter_by(is_active=True).count()
        return render_template(
            "dashboard.html",
            total_employees=total_employees,
            active_employees=active_employees,
            enrolled_count=enrolled_count,
            today_attempts=today_attempts,
            success_rate=success_rate,
            recent_logs=recent_logs,
        )

    @app.get("/employees")
    def employees():
        employees_list = Employee.query.order_by(Employee.last_name, Employee.first_name).all()
        roles = Role.query.order_by(Role.security_level.desc()).all()
        enrolled_ids = {
            item.employee_id
            for item in BiometricData.query.filter_by(is_active=True).all()
        }
        return render_template(
            "employees.html", employees=employees_list, roles=roles, enrolled_ids=enrolled_ids
        )

    @app.post("/employees")
    def add_employee():
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        department = request.form.get("department", "").strip()
        role = db.session.get(Role, request.form.get("role_id", type=int))
        if not all((first_name, last_name, email, department, role)):
            flash("Complete every field and choose a valid role.", "error")
            return redirect(url_for("employees"))
        if Employee.query.filter(func.lower(Employee.email) == email).first():
            flash("An employee with that email already exists.", "error")
            return redirect(url_for("employees"))
        db.session.add(
            Employee(
                role_id=role.id,
                first_name=first_name[:80],
                last_name=last_name[:80],
                email=email[:160],
                department=department[:100],
            )
        )
        db.session.commit()
        flash("Employee added. Face enrollment requires their explicit consent.", "success")
        return redirect(url_for("employees"))

    @app.post("/employees/<int:employee_id>/delete")
    def delete_employee(employee_id: int):
        employee = db.session.get(Employee, employee_id)
        if employee is None:
            flash("Employee not found.", "error")
            return redirect(url_for("employees"))
        db.session.delete(employee)
        db.session.commit()
        flash("Employee record, face template, and associated logs were deleted.", "success")
        return redirect(url_for("employees"))

    @app.get("/authentication")
    def authentication():
        employees_list = Employee.query.filter_by(is_active=True).order_by(
            Employee.last_name, Employee.first_name
        ).all()
        enrolled_ids = {
            item.employee_id
            for item in BiometricData.query.filter_by(is_active=True).all()
        }
        return render_template(
            "authentication.html", employees=employees_list, enrolled_ids=enrolled_ids
        )

    @app.post("/api/enroll/<int:employee_id>")
    def enroll_face(employee_id: int):
        payload = request.get_json(silent=True) or {}
        employee = db.session.get(Employee, employee_id)
        if employee is None or not employee.is_active:
            return jsonify(error="Active employee not found."), 404
        if payload.get("consent") is not True:
            return jsonify(error="Explicit consent is required before enrollment."), 400
        image_data = payload.get("image_data")
        if not isinstance(image_data, str):
            return jsonify(error="A camera image is required."), 400

        try:
            template = FaceMatcher.extract_template(image_data)
        except FaceInputError as exc:
            return jsonify(error=str(exc)), 400
        except Exception:
            current_app.logger.exception("Biometric enrollment failed")
            return (
                jsonify(error=IMAGE_PROCESSING_ERROR),
                422,
            )

        record = BiometricData.query.filter_by(employee_id=employee_id).first()
        if record is None:
            record = BiometricData(employee_id=employee_id)
            db.session.add(record)
        record.face_template = template
        record.consent_at = datetime.now(UTC)
        record.algorithm_version = FaceMatcher.algorithm_version
        record.is_active = True
        db.session.commit()
        return jsonify(message="Face template enrolled. The source image was discarded."), 201

    @app.post("/api/authenticate")
    def authenticate_face():
        payload = request.get_json(silent=True) or {}
        image_data = payload.get("image_data")
        if not isinstance(image_data, str):
            return jsonify(error="A camera image is required."), 400
        try:
            probe = FaceMatcher.extract_template(image_data)
        except FaceInputError as exc:
            return jsonify(error=str(exc)), 400
        except Exception:
            current_app.logger.exception("Face comparison failed")
            return (
                jsonify(error=IMAGE_PROCESSING_ERROR),
                422,
            )

        started = time.perf_counter()
        candidates = (
            db.session.query(BiometricData, Employee)
            .join(Employee)
            .filter(BiometricData.is_active.is_(True), Employee.is_active.is_(True))
            .all()
        )
        match = FaceMatcher.best_match(probe, candidates)
        processing_ms = round((time.perf_counter() - started) * 1000)
        threshold = current_app.config["BIOMETRIC_DISTANCE_THRESHOLD"]
        accepted = match is not None and match.distance <= threshold
        employee = match.employee if accepted else None

        log = AuthenticationLog(
            employee_id=employee.id if employee else None,
            result="MATCH" if accepted else "NO_MATCH",
            match_distance=match.distance if match else None,
            failure_reason=None if accepted else "No enrolled template met the match threshold",
            device_label="Local camera demo",
            processing_time_ms=processing_ms,
        )
        db.session.add(log)
        if employee:
            employee.last_login = datetime.now(UTC)
        db.session.commit()

        response = {
            "result": log.result,
            "match_distance": round(match.distance, 2) if match else None,
            "processing_time_ms": processing_ms,
            "timestamp": datetime.now(UTC).isoformat(),
            "message": "Match found" if employee else "No enrolled match found",
        }
        if employee:
            response["employee"] = {
                "name": employee.full_name,
                "role": employee.role.name,
                "department": employee.department,
            }
        return jsonify(response)

    @app.get("/logs")
    def logs():
        logs_list = AuthenticationLog.query.order_by(
            AuthenticationLog.attempt_timestamp.desc()
        ).limit(100).all()
        return render_template("logs.html", logs=logs_list)

    @app.get("/health")
    def health():
        return jsonify(status="ok", mode="local-demo")

    @app.cli.command("init-db")
    def init_db_command():
        """Create the database and default roles."""
        init_database()
        print("Database initialized with default roles.")

    @app.errorhandler(413)
    def request_too_large(_error):
        if request.path.startswith("/api/"):
            return jsonify(error="Image request is too large. Capture a smaller image."), 413
        return "Request too large", 413

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; "
            "script-src 'self'; connect-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(self), microphone=(), geolocation=()"
        )
        return response

    return app


app = create_app()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with app.app_context():
        init_database()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5001")), debug=False)
