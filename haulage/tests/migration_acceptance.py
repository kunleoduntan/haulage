"""Rehearse a starter master import using Velora's native Excel importer."""
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import openpyxl
import velora
from velora import dataimport, migration_centre
from velora.exceptions import PermissionDenied
from velora.meta.registry import registry
from haulage.migration_setup import MASTER_DOCTYPES
from haulage.setup_presets import seed_masters

FIXTURES = {
    "Trip Type": {"name": "Legacy Night Run", "trip_type_name": "Legacy Night Run"},
    "Fleet Service Category": {"name": "Cooling System", "category_name": "Cooling System"},
    "Transport Depot": {"name": "Old Depot", "depot_name": "Old Depot", "depot_type": "Company Yard"},
    "Route": {"name": "Legacy Route", "route_name": "Legacy Route", "origin": "Depot A", "destination": "Depot B"},
    "Shipping Line": {"name": "Legacy Shipping Line", "shipping_line_name": "Legacy Shipping Line"},
    "Consignee": {"name": "Legacy Receiver", "consignee_name": "Legacy Receiver", "customer": "LEGACY-CUST-7"},
    "Personnel": {"name": "LEGACY-DRIVER-7", "personnel_name": "Fixture Driver", "personnel_type": "Driver",
                  "engagement_type": "Employed", "employee": "LEGACY-EMP-7"},
    "Fleet Unit": {"name": "LEGACY-UNIT-7", "unit_number": "LEGACY-UNIT-7", "plate_number": "TEST-07",
                   "unit_type": "Truck", "ownership_type": "Owned", "assigned_driver": "LEGACY-DRIVER-7"},
    "Tyre": {"name": "LEGACY-TYRE-7", "tyre_serial": "LEGACY-TYRE-7", "fleet_unit": "LEGACY-UNIT-7"},
}


def workbook_values(raw, doctype, rows):
    book = openpyxl.load_workbook(BytesIO(raw))
    tab = book["Import"]
    mapping, unknown = dataimport.map_headers(registry.get(doctype), [cell.value for cell in tab[1]])
    assert not unknown
    for row in rows:
        values = dict(row)
        tab.append([values.get(spec["field"]) for spec in mapping.values()])
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def delivery_zip(raw, manifest, target):
    book = openpyxl.Workbook()
    plan = book.active
    plan.title = "Load and reconcile"
    plan.append(["Step", "DocType", "Workbook", "Load first", "Source rows",
                 "Accepted rows", "Rejected rows", "Verified by", "Notes"])
    plan.freeze_panes = "E2"
    for row in manifest["files"]:
        plan.append([row["step"], row["doctype"], row["file"], ", ".join(row["depends_on"])])
    for col, width in zip("ABCDEFGHI", (9, 27, 40, 27, 15, 15, 15, 25, 46)):
        plan.column_dimensions[col].width = width
    for cell in plan[1]:
        cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
        cell.fill = openpyxl.styles.PatternFill("solid", fgColor="125E63")
    plan.auto_filter.ref = plan.dimensions
    data = BytesIO()
    book.save(data)
    with ZipFile(BytesIO(raw)) as native, ZipFile(target, "w", ZIP_DEFLATED) as output:
        for name in native.namelist():
            if name.startswith("data/") or name == "manifest.json":
                output.writestr(name, native.read(name))
        output.writestr("LOAD-ORDER.xlsx", data.getvalue())
        output.writestr("START-HERE.txt",
                        "Haulage starter masters\n"
                        "Use LOAD-ORDER.xlsx to prepare and reconcile the nine workbooks. The Import sheets are blank.\n"
                        "Keep source IDs only when you intend to retain them. Check each file before applying.\n"
                        "Use atomic insert for each approved file. Reconcile counts and links after every import.\n"
                        "Trip Types and Fleet Service Categories may already be seeded. Match and reuse them.\n"
                        "See the migration runbook in the installation bundle before importing.\n")


with TemporaryDirectory() as temp:
    url = os.environ.get("HAULAGE_TEST_DB_URL") or f"sqlite:///{Path(temp) / 'migration.db'}"
    velora.init(velora.configure(db_url=url, apps=["haulage"]))
    velora.migrate()
    seed_masters()
    with velora.session_as(velora.Session("migration-manager@test.local", frozenset({"System Manager"}))):
        raw, _, manifest = migration_centre.build_package(
            doctypes=list(MASTER_DOCTYPES), samples=0, standard_sets=False
        )
        assert not manifest["skipped"], manifest["skipped"]
        names = [item["doctype"] for item in manifest["files"]]
        assert set(names) == set(MASTER_DOCTYPES)
        assert names.index("Personnel") < names.index("Fleet Unit") < names.index("Tyre")
        with ZipFile(BytesIO(raw)) as package:
            for item in manifest["files"]:
                name, file_name = item["doctype"], item["file"]
                blank = package.read(file_name)
                assert item["sample_lines"] == 0
                before = velora.get_count(name)
                sample = workbook_values(blank, name, [FIXTURES[name]])
                check = dataimport.import_file(name, sample, file_name,
                                               dataimport.Options(dry_run=True, atomic=True, keep_names=True))
                assert check.created == 1 and not check.failed and check.rolled_back, check.errors
                assert velora.get_count(name) == before
                result = dataimport.import_file(name, sample, file_name,
                                                dataimport.Options(atomic=True, keep_names=True))
                assert result.created == 1 and not result.failed, result.errors
                assert velora.get_doc(name, FIXTURES[name]["name"]).name == FIXTURES[name]["name"]

            tyre = next(item["file"] for item in manifest["files"] if item["doctype"] == "Tyre")
            invalid = workbook_values(package.read(tyre), "Tyre", [
                {"name": "ATOMIC-GOOD", "tyre_serial": "ATOMIC-GOOD", "fleet_unit": "LEGACY-UNIT-7"},
                {"name": "ATOMIC-BAD", "tyre_serial": "ATOMIC-BAD", "fleet_unit": "DOES-NOT-EXIST"},
            ])
            rollback = dataimport.import_file("Tyre", invalid, tyre, dataimport.Options(atomic=True, keep_names=True))
            assert rollback.failed == 1 and rollback.rolled_back and not rollback.created
            assert velora.get_count("Tyre", filters={"name": "ATOMIC-GOOD"}) == 0
        assert velora.get_doc("Fleet Unit", "LEGACY-UNIT-7").assigned_driver == "LEGACY-DRIVER-7"
        if target := os.environ.get("HAULAGE_MIGRATION_PACK"):
            delivery_zip(raw, manifest, target)
    with velora.session_as(velora.Session("fleet-officer@test.local", frozenset({"Haulage Fleet Officer"}))):
        try:
            dataimport.import_file("Tyre", invalid, tyre, dataimport.Options(dry_run=True))
        except PermissionDenied:
            pass
        else:
            raise AssertionError("A Fleet Officer should not run the System Manager master import.")
print("PASS nine Excel imports, original IDs, dry-run isolation, linked masters, atomic rollback and import role")
