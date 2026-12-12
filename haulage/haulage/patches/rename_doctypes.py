"""Rename existing Haulage storage before Velora synchronises the new schemas."""

from sqlalchemy import MetaData, Table, inspect, select

from velora import db
from velora.db.system import saved_report, setting
from velora.db.tables import table_name
from velora.exceptions import PatchError
from velora.meta.registry import registry
from velora.naming import STANDALONE_RULE_KEY

RENAMES = {
    "Haulage Trip": "Dispatch Trip",
    "Haulage Depot": "Transport Depot",
    "Haulage Maintenance Work Order": "Fleet Maintenance Job",
    "Haulage Monthly Billing Review": "Monthly Billing Review",
    "Haulage Settings": "Fleet Operations Settings",
}
SETTINGS = "Haulage Settings"

# These framework references are model identifiers, rather than display text.
REFERENCES = (
    ("velora_version", "ref_doctype", "docname"),
    ("velora_doc_share", "doctype", "docname"),
    ("velora_role_permission", "doctype", None),
    ("velora_role_permission_level", "doctype", None),
    ("velora_role_field_permission", "doctype", None),
    ("velora_row_policy", "doctype", None),
    ("vl_file", "attached_doctype", "attached_name"),
    ("vl_workflow_definition", "doctype", None),
    ("vl_workflow_instance", "doctype", "document_name"),
    ("vl_custom_script", "doctype", None),
    ("vl_print_format", "doctype", None),
    ("vl_document_signature", "doctype", "document_name"),
    ("tab_naming_series_rule", "document_type", None),
    ("tab_fleet_ledger_entry", "reference_doctype", "reference_name"),
    ("tab_client_deduction_line", "reference_doctype", "reference_name"),
)


def _update_references(conn, table, type_column, name_column, old, new):
    if type_column not in table.c:
        return
    kind = table.c[type_column]
    if old == SETTINGS and name_column is not None and name_column in table.c:
        name = table.c[name_column]
        conn.execute(table.update().where(kind == old, name == old).values({name_column: new}))
    conn.execute(table.update().where(kind == old).values({type_column: new}))


def execute():
    with db.transaction() as conn:
        tables = set(inspect(conn).get_table_names())
        quote = conn.dialect.identifier_preparer.quote
        metadata = MetaData()
        references = list(REFERENCES)
        references.extend(
            (table_name(meta.name), "parenttype", "parent")
            for meta in registry.all() if meta.app == "haulage" and meta.istable
        )
        for old, new in RENAMES.items():
            old_table, new_table = table_name(old), table_name(new)
            if old_table not in tables:
                continue
            if new_table in tables:
                raise PatchError(f"Both {old_table} and {new_table} exist. Resolve the duplicate tables before migration.")
            conn.exec_driver_sql(f"ALTER TABLE {quote(old_table)} RENAME TO {quote(new_table)}")
            if old == SETTINGS:
                table = Table(new_table, metadata, autoload_with=conn)
                conn.execute(table.update().where(table.c.name == old).values(name=new))

        for table_name_value, type_column, name_column in references:
            if table_name_value not in tables:
                continue
            table = Table(table_name_value, metadata, autoload_with=conn)
            for old, new in RENAMES.items():
                _update_references(conn, table, type_column, name_column, old, new)

        for old, new in RENAMES.items():
            conn.execute(setting.update().where(setting.c.key == STANDALONE_RULE_KEY + old)
                         .values(key=STANDALONE_RULE_KEY + new))
            rows = conn.execute(select(saved_report.c.id, saved_report.c.spec)
                                .where(saved_report.c.doctype == old)).all()
            for report_id, spec in rows:
                spec = {**spec, "doctype": new}
                conn.execute(saved_report.update().where(saved_report.c.id == report_id)
                             .values(doctype=new, spec=spec))
