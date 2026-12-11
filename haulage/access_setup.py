"""Register the Haulage role catalogue in the active company database."""
from sqlalchemy import insert, select

from velora import db
from velora.db.system import role_definition
from velora.document.document import now

from .setup_presets import preset


def install_roles():
    definitions = preset("roles")
    with db.transaction() as conn:
        existing = set(conn.execute(select(role_definition.c.name).where(
            role_definition.c.name.in_(definitions)
        )).scalars())
        for name, description in definitions.items():
            if name not in existing:
                conn.execute(insert(role_definition).values(
                    name=name, description=description, is_active=True, is_system=False,
                    created_by="Administrator", created_on=now(),
                ))
