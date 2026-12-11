"""Exercise independent PostgreSQL sessions against a disposable test database."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import os

import velora
from velora.exceptions import TimestampMismatchError

url = os.environ["HAULAGE_TEST_DB_URL"]
if not url.startswith("postgresql"):
    raise ValueError("This test requires an isolated PostgreSQL database.")
velora.init(velora.configure(db_url=url, apps=["haulage"]))
velora.migrate()
unit = velora.new_doc("Fleet Unit", unit_number="CONCURRENT-01", unit_type="Truck",
                      ownership_type="Owned", plate_number="CONCURRENT").insert()
start = Barrier(8, timeout=15)


def create_trip(task):
    with velora.session_as(velora.Session(f"dispatcher-{task}@test.local", roles=["Haulage Dispatcher"])):
        start.wait()
        return velora.new_doc("Dispatch Trip", fleet_unit=unit.name, opening_odometer=task,
                              closing_odometer=task + 10).insert().name


with ThreadPoolExecutor(max_workers=8) as workers:
    names = list(workers.map(create_trip, range(8)))
assert len(set(names)) == 8
assert velora.get_count("Dispatch Trip") == 8
first = velora.get_doc("Dispatch Trip", names[0])
stale = velora.get_doc("Dispatch Trip", names[0])
first.closing_odometer = 40
first.save()
stale.closing_odometer = 50
try:
    stale.save()
except TimestampMismatchError:
    pass
else:
    raise AssertionError("A stale save must not replace the latest record.")
assert velora.get_doc("Dispatch Trip", names[0]).closing_odometer == 40
print("PASS eight concurrent inserts allocate unique document names and a stale save is rejected")
