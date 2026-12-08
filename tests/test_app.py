from datetime import UTC, datetime

import pytest

from app import FaceMatcher
from face_matcher import FaceMatch
from models import AuthenticationLog, BiometricData, Employee, Role, db


@pytest.mark.parametrize("path", ["/", "/employees", "/authentication", "/logs", "/health"])
def test_pages_and_health_are_available(client, path):
    response = client.get(path)
    assert response.status_code == 200


def test_add_employee_requires_valid_role_and_prevents_duplicate_email(client, app):
    role_id = Role.query.first().id
    form = {
        "first_name": "Rhea",
        "last_name": "Example",
        "email": "RHEA@example.test",
        "department": "Research",
        "role_id": str(role_id),
    }
    assert client.post("/employees", data=form).status_code == 302
    assert client.post("/employees", data=form).status_code == 302
    with app.app_context():
        assert Employee.query.count() == 1
        assert Employee.query.first().email == "rhea@example.test"


def test_enrollment_requires_explicit_consent(client, app, monkeypatch):
    with app.app_context():
        employee = Employee(
            first_name="Rhea", last_name="Example", email="rhea@example.test",
            department="Research", role_id=Role.query.first().id,
        )
        db.session.add(employee)
        db.session.commit()
        employee_id = employee.id
    monkeypatch.setattr(
        FaceMatcher, "extract_template", classmethod(lambda cls, _image: b"template")
    )
    response = client.post(
        f"/api/enroll/{employee_id}", json={"image_data": "ignored", "consent": False}
    )
    assert response.status_code == 400
    with app.app_context():
        assert BiometricData.query.count() == 0


def test_successful_enrollment_and_unknown_attempt_are_logged_without_identity(
    client, app, monkeypatch
):
    with app.app_context():
        employee = Employee(
            first_name="Rhea", last_name="Example", email="rhea@example.test",
            department="Research", role_id=Role.query.first().id,
        )
        db.session.add(employee)
        db.session.commit()
        employee_id = employee.id
    monkeypatch.setattr(
        FaceMatcher, "extract_template", classmethod(lambda cls, _image: b"template")
    )
    enrollment = client.post(
        f"/api/enroll/{employee_id}", json={"image_data": "ignored", "consent": True}
    )
    assert enrollment.status_code == 201

    monkeypatch.setattr(
        FaceMatcher, "best_match", classmethod(lambda cls, _probe, _candidates: None)
    )
    response = client.post("/api/authenticate", json={"image_data": "ignored"})
    assert response.status_code == 200
    assert response.json["result"] == "NO_MATCH"
    with app.app_context():
        log = AuthenticationLog.query.one()
        assert log.employee_id is None
        assert log.failure_reason
        assert BiometricData.query.one().face_template == b"template"


def test_match_logs_employee_and_returns_role(client, app, monkeypatch):
    with app.app_context():
        employee = Employee(
            first_name="Rhea", last_name="Example", email="rhea@example.test",
            department="Research", role_id=Role.query.first().id,
        )
        db.session.add(employee)
        db.session.flush()
        db.session.add(BiometricData(
            employee_id=employee.id,
            face_template=b"template",
            algorithm_version="test",
            consent_at=datetime.now(UTC),
        ))
        db.session.commit()
        employee_id = employee.id

    monkeypatch.setattr(
        FaceMatcher, "extract_template", classmethod(lambda cls, _image: b"template")
    )
    monkeypatch.setattr(
        FaceMatcher,
        "best_match",
        classmethod(lambda cls, _probe, candidates: FaceMatch(candidates[0][1], 12.5)),
    )
    response = client.post("/api/authenticate", json={"image_data": "ignored"})
    assert response.status_code == 200
    assert response.json["result"] == "MATCH"
    assert response.json["employee"]["role"] == "Administrator"
    with app.app_context():
        log = AuthenticationLog.query.one()
        assert log.employee_id == employee_id
        assert log.match_distance == 12.5


def test_employee_deletion_removes_template_and_linked_logs(client, app):
    with app.app_context():
        employee = Employee(
            first_name="Rhea", last_name="Example", email="rhea@example.test",
            department="Research", role_id=Role.query.first().id,
        )
        db.session.add(employee)
        db.session.flush()
        db.session.add(BiometricData(
            employee_id=employee.id, face_template=b"template", algorithm_version="test",
            consent_at=datetime.now(UTC),
        ))
        db.session.add(AuthenticationLog(
            employee_id=employee.id, result="MATCH", processing_time_ms=12
        ))
        db.session.commit()
        employee_id = employee.id
    response = client.post(f"/employees/{employee_id}/delete")
    assert response.status_code == 302
    with app.app_context():
        assert Employee.query.count() == 0
        assert BiometricData.query.count() == 0
        assert AuthenticationLog.query.count() == 0


def test_enrollment_rejects_missing_image(client, app):
    with app.app_context():
        employee = Employee(
            first_name="Rhea", last_name="Example", email="rhea@example.test",
            department="Research", role_id=Role.query.first().id,
        )
        db.session.add(employee)
        db.session.commit()
        employee_id = employee.id
    response = client.post(f"/api/enroll/{employee_id}", json={"consent": True})
    assert response.status_code == 400


def test_authentication_rejects_missing_image(client):
    response = client.post("/api/authenticate", json={})
    assert response.status_code == 400
