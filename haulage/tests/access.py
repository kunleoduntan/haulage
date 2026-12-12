"""Role and settings boundaries using non-Administrator company sessions."""
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import velora
from sqlalchemy import select
from velora import db
from velora.db.system import role_definition
from velora.exceptions import PermissionDenied
from velora.meta.registry import registry
from velora.permissions import has_permission
from velora.reporting.runner import check_report_access, run_report

from haulage.access_setup import install_roles
from haulage.setup_presets import apply_chart, preset


@contextmanager
def as_role(role):
    with velora.session_as(velora.Session(f'{role.lower().replace(" ", "-")}@test.local', roles=[role])):
        yield


def denied(action):
    try:
        action()
    except PermissionDenied:
        return
    raise AssertionError("Expected PermissionDenied")


with TemporaryDirectory() as folder:
    velora.init(velora.configure(db_url=os.environ.get("HAULAGE_TEST_DB_URL") or f"sqlite:///{Path(folder) / 'access.db'}", apps=['haulage']))
    velora.migrate()
    install_roles()
    install_roles()
    with db.transaction() as conn:
        actual = conn.execute(select(role_definition.c.name)).scalars().all()
        assert set(actual) == set(preset('roles'))

    with as_role('System Manager'):
        for meta in registry.all():
            if meta.app == 'haulage' and not meta.istable:
                assert all(has_permission(meta, action) for action in ('read', 'report', 'export', 'print')), meta.name
        for report in registry.reports():
            if report.app == 'haulage':
                check_report_access(report)
        unit = velora.new_doc('Fleet Unit', unit_number='AUTH-01', unit_type='Truck',
                              plate_number='TEST', ownership_type='Owned').insert()
        velora.new_doc('Fleet Operations Settings', name='Fleet Operations Settings',
                       default_axle_load_limit_kg=8000, speed_limit_kmh=85).insert()
        assert not has_permission(registry.get('Fleet Ledger Entry'), 'write')
    with as_role('Haulage Dispatcher'):
        order = velora.new_doc('Freight Order', customer='C1', order_date='2026-11-01', required_date='2026-11-02',
                               pickup_point='Depot', cargo_quantity=10).insert()
        trip = velora.new_doc('Dispatch Trip', haulage_order=order.name, fleet_unit=unit.name,
                              opening_odometer=10, closing_odometer=30).insert()
        assert trip.distance_km == 20
        denied(trip.submit)
        denied(lambda: velora.get_doc('Fleet Operations Settings', 'Fleet Operations Settings'))
        denied(apply_chart)
        trip.revenue_override = 1
        trip.revenue_override_amount = 25
        trip.revenue_override_reason = 'Unauthorized override'
        denied(trip.save)

    with as_role('Haulage Operations Manager'):
        trip = velora.get_doc('Dispatch Trip', trip.name)
        assert not trip.revenue_override
        trip.submit()
        assert trip.docstatus == 1

    with as_role('Haulage Telematics Officer'):
        ping = velora.new_doc('GPS Ping', fleet_unit=unit.name, ping_timestamp='2026-11-11 12:00:00',
                              latitude=6.45, longitude=3.39, speed_kmh=90).insert()
        assert ping.speed_assessment == 'Overspeed'
        denied(lambda: velora.get_doc('Fleet Operations Settings', 'Fleet Operations Settings'))

    with as_role('Haulage Auditor'):
        assert run_report('Haulage Trip Status').rows
        denied(lambda: velora.new_doc('GPS Ping').insert())
        denied(lambda: run_report('Fleet Chart Template'))

    with as_role('Haulage Executive Viewer'):
        assert run_report('Haulage Fleet Status').rows
        denied(lambda: run_report('Open GPS Alerts'))

print('PASS role catalogue, non-Administrator System Manager coverage, operational grants and server-side denials')
