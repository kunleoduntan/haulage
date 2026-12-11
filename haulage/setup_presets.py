"""Company-local operating presets and a reviewed, additive ERP chart pack."""
import json
from importlib.resources import files

from velora import db, get_list, new_doc
from velora.exceptions import PermissionDenied, ValidationError
from velora.meta.registry import registry
from velora.permissions import get_session
from velora.reporting.model import Column, ReportBuilder


def preset(name):
    return json.loads(files("haulage").joinpath("presets", name + ".json").read_text(encoding="utf-8"))


def seed_masters():
    for doctype, entries in preset("operating_masters").items():
        key = "trip_type_name" if doctype == "Trip Type" else "category_name"
        for values in entries:
            if not get_list(doctype, filters={key: values[key]}, fields=["name"], limit=1, ignore_permissions=True):
                new_doc(doctype, **values).insert(ignore_permissions=True)


def _erp_available():
    return "velora_erp" in registry.apps and registry.exists("Account") and registry.get("Account").app == "velora_erp"


def _by_code(doctype, field, codes, fields):
    return {row[field]: row for row in get_list(
        doctype, filters=[[field, "in", sorted(codes)]], fields=["name", field, *fields], limit=len(codes)
    )}


def chart_plan():
    entries = preset("fleet_chart")["accounts"]
    if not _erp_available():
        return [(row, "VeloraERP required", {}) for row in entries]
    accounts = _by_code(
        "Account", "account_code", {row[key] for row in entries for key in ("code", "parent")},
        ["account_name", "account_group", "account_type", "parent_account", "root_type",
         "disabled", "is_group", "is_control_account"],
    )
    groups = _by_code("Account Group", "group_code", {row["group"] for row in entries}, ["root_type", "disabled"])
    types = _by_code("Account Type", "name", {row["account_type"] for row in entries}, ["root_type", "disabled"])
    plan = []
    for row in entries:
        group, account_type = groups.get(row["group"]), types.get(row["account_type"])
        parent, current = accounts.get(row["parent"]), accounts.get(row["code"])
        if (not group or group["disabled"] or group["root_type"] != row["root_type"] or not account_type
                or account_type["disabled"] or account_type["root_type"] != row["root_type"] or not parent
                or parent["disabled"] or not parent["is_group"] or parent["account_group"] != group["name"]
                or parent["account_type"] != row["parent_type"] or parent["root_type"] != row["root_type"]):
            plan.append((row, "Check ERP anchor", {}))
            continue
        values = dict(account_group=group["name"], account_type=account_type["name"],
                      parent_account=parent["name"])
        if current:
            compatible = (not current["is_group"] and not current["is_control_account"] and not current["disabled"]
                          and current["root_type"] == row["root_type"]
                          and all(current[key] == value for key, value in values.items())
                          and (row["origin"] == "VeloraERP standard" or current["account_name"] == row["title"]))
            status = "Present" if compatible else "Code conflict"
        else:
            status = "Ready to add"
        plan.append((row, status, values))
    return plan


def apply_chart():
    session = get_session()
    if session.user != "Administrator" and "System Manager" not in session.roles:
        raise PermissionDenied("Only a System Manager can apply the fleet chart template.")
    with db.transaction():
        plan = chart_plan()
        issues = [f"{row['code']} ({status})" for row, status, _ in plan if status not in ("Present", "Ready to add")]
        if issues:
            raise ValidationError("Review Fleet Chart Template before applying. " + ", ".join(issues))
        for row, status, values in plan:
            if status == "Ready to add":
                if row.get("standard_tax_treatment"):
                    values["tax_treatment"] = row["standard_tax_treatment"]
                new_doc("Account", account_code=row["code"], account_name=row["title"],
                        is_group=0, is_control_account=0, **values).insert()


def chart_report(filters):
    report = ReportBuilder("Fleet Chart Template", [
        Column("code", "Account Code"), Column("title", "Account"),
        Column("parent", "ERP Parent Code"), Column("group", "ERP Account Group"),
        Column("account_type", "ERP Account Type"), Column("root_type", "Financial Class"),
        Column("origin", "Source"), Column("status", "Company Status"),
    ])
    for row, status, _ in chart_plan():
        report.row({**row, "status": status})
    return report


def install():
    from .access_setup import install_roles
    from .print_formats import install as install_prints

    install_prints()
    seed_masters()
    install_roles()
