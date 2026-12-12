"""Measure a scoped report against synthetic records in a disposable PostgreSQL database."""
from datetime import datetime
from io import BytesIO
import os
from time import perf_counter
import zipfile

import velora
from velora import db
from velora.reporting.runner import run_report
from velora.reporting.service import export_report

url = os.environ["HAULAGE_TEST_DB_URL"]
if not url.startswith("postgresql"):
    raise ValueError("This test requires an isolated PostgreSQL database.")
velora.init(velora.configure(db_url=url, apps=["haulage"]))
velora.migrate()
unit = velora.new_doc("Fleet Unit", unit_number="VOLUME-01", unit_type="Truck",
                      ownership_type="Owned", plate_number="BENCHMARK").insert()
with db.transaction() as conn:
    # Set-based synthetic fixture loading. Normal transaction entry points are
    # tested separately in smoke.py and concurrency.py.
    conn.exec_driver_sql("""
        INSERT INTO tab_dispatch_trip
          (name, docstatus, fleet_unit, actual_departure, planned_arrival, actual_arrival, distance_km)
        SELECT 'BENCH-' || n, CASE WHEN mod(n, 10) = 0 THEN 2 ELSE 1 END,
               %(fleet)s, %(start)s + (mod(n, 100)) * interval '1 day',
               %(start)s + (mod(n, 100)) * interval '1 day' + interval '1 hour',
               %(start)s + (mod(n, 100)) * interval '1 day' + interval '2 hours', 10
          FROM generate_series(1, 20000) AS n
    """, {"fleet": unit.name, "start": datetime(2026, 1, 1)})
    conn.exec_driver_sql("ANALYZE tab_dispatch_trip")
filters = {"from_date": "2026-01-01", "to_date": "2026-01-07", "fleet_unit": unit.name}
start = perf_counter()
report = run_report("Dispatch Performance", filters)
report_seconds = perf_counter() - start
assert len(report.rows) == 1200
assert all(row.values["arrival_result"] == "Late" for row in report.rows)
start = perf_counter()
xlsx, _ = export_report("Dispatch Performance", filters)
xlsx_seconds = perf_counter() - start
assert zipfile.is_zipfile(BytesIO(xlsx))
print(f"PASS 20,000 synthetic trips, 1,200 matching active rows: report {report_seconds:.3f}s, XLSX {xlsx_seconds:.3f}s")
