"""Database initialization and default role definitions."""

from models import Role, db

DEFAULT_ROLES = (
    ("Administrator", "Local prototype administrator", 4),
    ("Security Officer", "Reviews access events", 3),
    ("Manager", "Department manager", 2),
    ("Employee", "Standard employee", 1),
)


def init_database() -> None:
    db.create_all()
    for name, description, level in DEFAULT_ROLES:
        if not Role.query.filter_by(name=name).first():
            db.session.add(Role(name=name, description=description, security_level=level))
    db.session.commit()
