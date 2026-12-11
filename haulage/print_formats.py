"""Install native print formats once, preserving company edits."""
from importlib.resources import files

from sqlalchemy import insert, select

from velora import db
from velora.document.document import now
from velora.printing import formats
from velora.printing_jinja import validate

FORMATS = (
    ("dispatch-sheet", "Dispatch Sheet", "Dispatch Trip"),
    ("freight-confirmation", "Freight Order Confirmation", "Freight Order"),
    ("fuel-ticket", "Fuel Issue Ticket", "Fuel Issue"),
    ("maintenance-card", "Maintenance Job Card", "Fleet Maintenance Job"),
    ("payment-advice", "Client Payment Advice Statement", "Client Payment Advice"),
)


def install():
    resources = files("haulage").joinpath("print_templates")
    css = resources.joinpath("layout.html").read_text(encoding="utf-8")
    with db.transaction() as conn:
        for key, title, doctype in FORMATS:
            format_id = f"haulage-{key}"
            if conn.execute(select(formats.c.id).where(formats.c.id == format_id)).first():
                continue
            template = css + resources.joinpath(key + ".html").read_text(encoding="utf-8")
            validate(template)
            when = now()
            conn.execute(insert(formats).values(
                id=format_id, name=title, doctype=doctype, template=template,
                settings={}, owner="Administrator", created_on=when, modified_on=when,
            ))
