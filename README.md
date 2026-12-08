# BISY2007 · Local Identity & Access Prototype

A local-first employee directory and biometric access-control prototype. It combines Flask, SQLAlchemy, SQLite, and OpenCV's Local Binary Patterns Histograms (LBPH) face matcher with a small audit dashboard.

> **Research/demo software only.** This project is not suitable for real access control, identity proofing, employment decisions, surveillance, or any high-impact use. LBPH is a classical face-texture matcher, not a modern face-embedding model. There is no liveness detection, threat model, calibration study, demographic evaluation, or production authentication layer. A match is not proof of identity.

## What it does

- Maintains employee profiles and role labels in a local SQLite database.
- Lets a person explicitly opt in before their face is enrolled.
- Detects one face in a camera capture and produces an OpenCV LBPH histogram template.
- Compares a capture against enrolled templates and records a match distance.
- Records unmatched attempts without saving an image or associating the attempt with a person.
- Deletes an employee's biometric template and linked audit records when the employee record is deleted.
- Processes camera images in memory; only the generated face template is stored.

The match threshold is an experimental setting, not a validated accuracy guarantee. The application has no login system or authorization boundary; roles are descriptive metadata for this demonstration.

## Requirements

- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Python 3.11 or newer (the CI matrix currently covers 3.11–3.14)
- A webcam for the camera workflow (optional; other pages work without one)
- A browser that grants camera access to `localhost`

## Run locally

```bash
uv lock                             # resolve dependencies and write uv.lock
uv sync --locked --all-groups
uv run flask --app app init-db
uv run flask --app app run
```

Open <http://127.0.0.1:5000>. Add a fictional profile under **People**, then open **Identity check**. Camera access is requested only after selecting **Start camera**. Enrollment requires the consent checkbox. The camera stream is stopped when the page is closed or you press **Stop**.

The application creates its database in `instance/bisy2007.sqlite3`. Set `DATABASE_URL` to override the database URI; SQLite is the only bundled database driver. Set `SECRET_KEY` to a random value for a persistent local session key. The app generates a temporary random key when this variable is absent. Event times are stored in UTC; the dashboard's **today** counter follows the computer's local time zone.

Optional matcher setting:

```bash
BIOMETRIC_DISTANCE_THRESHOLD=80 uv run flask --app app run
```

Lower LBPH chi-square distance means a closer histogram match. This default is an example threshold only; do not interpret it as calibrated performance.

## Tests and lint

```bash
uv run pytest
uv run ruff check .
```

Dependencies are declared in `pyproject.toml`; commit the generated `uv.lock` so installs use the same resolved versions. GitHub Actions installs uv, syncs the environment, and runs the same checks on each push and pull request.

## Data handling and limitations

- Do not enroll people without their informed permission. Use fictional profiles and consenting participants for a demo.
- Face templates are biometric data and remain sensitive. This prototype stores them unencrypted in a local SQLite file; protect the device and database file.
- Enrollment images are decoded in memory and are not written to disk. The generated LBPH template is retained until the employee is deleted or the database is removed.
- The browser sends a compressed camera frame to the local Flask service. Keep the service bound to `127.0.0.1`; do not expose it to a network.
- Deleting an employee removes their template and associated authentication events. Unknown attempts are retained without an identity link.
- No camera image, liveness signal, or meaningful identity confidence score is retained. The dashboard's match rate is a descriptive count of this demo's own event history.
- Face detection and matching can fail under changes in lighting, pose, camera quality, and other conditions. No demographic or accessibility evaluation has been performed.

For any real deployment, replace this prototype with a properly assessed access-control design, add authentication and authorization, conduct privacy and security reviews, define retention and deletion controls, and independently validate accuracy, fairness, liveness, and threat resistance.

## Project structure

```text
app.py              Flask app factory, HTML routes, JSON API, CLI
database.py         Database setup and default roles
face_matcher.py     Image validation, face detection, LBPH templates/matching
models.py           Employee, role, biometric template, audit-event models
templates/          Server-rendered pages
static/             Responsive UI and camera interactions
tests/              Route, data handling, and matcher tests
```
