import os
from pathlib import Path
import tempfile
import zipfile
from io import BytesIO

import velora
from velora.exceptions import ValidationError
from haulage.amortisation import repayment_schedule
from datetime import date
from decimal import Decimal
from velora.reporting.runner import run_report
from velora.reporting.service import export_report

def insert(doctype, **values):
    return velora.new_doc(doctype, **values).insert()

def rejects(action, message):
    try:
        action()
    except ValidationError as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError(message)

with tempfile.TemporaryDirectory() as temp:
    cfg = velora.configure(db_url=os.environ.get("HAULAGE_TEST_DB_URL") or 'sqlite:///' + str(Path(temp) / 'haulage.db'), apps=['haulage'])
    velora.init(cfg)
    velora.migrate()
    print('PASS fresh schema migration')
    with velora.session_as(velora.Session('Administrator', roles=['System Manager'])):
        insert('Fleet Operations Settings', name='Fleet Operations Settings', default_axle_load_limit_kg=7000)
        unit = insert('Fleet Unit', unit_number='U1', unit_type='Truck', plate_number='TEST', ownership_type='Owned')
        contract = insert('Fleet Service Agreement', contract_title='Demo', customer='C1', contract_type='Ad-hoc Trip-Based',
                          contract_period_from='2026-01-01', contract_period_to='2026-12-31')
        assert contract.name.startswith('FSA-'), contract.name
        model = insert('Billing Model', billing_model_name='Per KM', billing_type='Per KM', rate_amount=50, haulage_contract=contract.name)
        rejects(lambda: insert('Dispatch Trip', fleet_unit=unit.name, opening_odometer=20, closing_odometer=10), 'Closing odometer')
        trip = insert('Dispatch Trip', fleet_unit=unit.name, opening_odometer=0, closing_odometer=10, tare_weight_kg=3000,
                      gross_weight_kg=11000, billing_model=model.name,
                      surcharge_lines=[{'surcharge_type':'Distance Surcharge','amount':20,'approved':1}])
        assert trip.distance_km == 10 and trip.trip_revenue == 500 and trip.total_surcharge == 20 and trip.axle_load_compliant == 0
        trip.submit()
        print('PASS trip calculations, child surcharge, validation and operational submit')
        fuel = insert('Fuel Issue', fleet_unit=unit.name, trip=trip.name, issue_date='2026-11-01',
                      issue_method='Company Pump', litres_issued=10, rate_per_litre=125)
        fuel.submit()
        second = insert('Fuel Issue', fleet_unit=unit.name, trip=trip.name, issue_date='2026-11-02',
                        issue_method='Client-Supplied', litres_issued=20, rate_per_litre=125)
        assert second.consumption_anomaly_flag == 1
        second.submit()
        data = run_report('Haulage Fuel Cost by Unit', {'trip':trip.name})
        assert data.rows[0].values['m_0'] == 1250 and data.rows[0].values['m_1'] == 2500
        fuel.cancel()
        assert not run_report('Haulage Fuel Cost by Unit', {'trip':trip.name}).rows[0].values['m_0']
        xlsx, _ = export_report('Haulage Fuel Cost by Unit', {'trip':trip.name})
        assert zipfile.is_zipfile(BytesIO(xlsx))
        print('PASS fuel calculation, anomaly, active report, cancellation exclusion and XLSX')
        maintenance = insert('Fleet Maintenance Job', title='Service', fleet_unit=unit.name, work_type='Preventive',
                             reported_date='2026-11-01', labour_hours=2, labour_rate=15,
                             parts_used=[{'item_name':'Filter','quantity':2,'unit_cost':10}])
        assert maintenance.total_cost == 50 and maintenance.parts_used[0].total_cost == 20
        print('PASS maintenance child and parent totals')
        advice = insert('Client Payment Advice', customer='C1', period_from='2026-11-01', period_to='2026-11-30',
                        gross_amount_invoiced=100, actual_amount_received=0,
                        deduction_lines=[{'deduction_type':'Other','amount':20}])
        assert advice.net_amount_expected == 80 and advice.variance_amount == -80
        rejects(advice.submit, 'not submittable')
        rejects(lambda: insert('Fleet Ledger Entry'), 'read-only evidence register')
        assert not velora.get_list('Fleet Ledger Entry')
        print('PASS payment advice arithmetic and financial submission guard')
        for report in ('Haulage Fleet Status','Haulage Trip Status','Haulage Damage Claims by Status','Haulage Maintenance Cost by Unit'):
            run_report(report)
        print('PASS all five native report definitions execute')

        settings = velora.get_doc('Fleet Operations Settings', 'Fleet Operations Settings')
        settings.speed_limit_kmh = 80
        settings.save()
        ping = insert('GPS Ping', fleet_unit=unit.name, ping_timestamp='2026-11-10 12:00:00',
                      latitude=6.45, longitude=3.39, speed_kmh=85)
        assert ping.speed_assessment == 'Overspeed' and ping.assessed_speed_limit == 80
        rejects(lambda: insert('GPS Ping', fleet_unit=unit.name, ping_timestamp='2026-11-10 12:10:00',
                               latitude=6.45, longitude=3.39, fuel_level_pct=101), 'valid range')
        result = run_report('Haulage GPS Speed Review', {'fleet_unit': unit.name})
        assert any(row.values.get('label') == 'Overspeed' for row in result.rows)
        print('PASS GPS reading validation, speed assessment and native review report')

        facility = insert('Fleet Financing Facility', facility_name='Test loan', lender='L1',
                          principal_amount='1000.00', interest_rate=12, tenor_months=3,
                          start_date='2026-01-31', repayment_frequency='Monthly',
                          apportionment_method='Equal Split Across Units', generate_schedule=1,
                          financed_unit_batch=[{'fleet_unit': unit.name}])
        schedule = facility.repayment_schedule
        assert [str(row.due_date)[:10] for row in schedule] == ['2026-02-28', '2026-03-31', '2026-04-30']
        assert sum(row.principal_amount for row in schedule) == 1000
        assert facility.financed_unit_batch[0].apportionment_percent == 100
        assert facility.generate_schedule == 0
        facility.save()
        assert len(facility.repayment_schedule) == 3
        facility.repayment_schedule[0].status = 'Paid'
        facility.save()
        facility.set('repayment_schedule', [])
        facility.generate_schedule = 1
        rejects(facility.save, 'pending')
        assert velora.get_doc(facility.doctype, facility.name).repayment_schedule[0].status == 'Paid'
        zero = repayment_schedule(Decimal('100.00'), Decimal(0), 3, 'Monthly', date(2026, 1, 31))
        assert [row['principal_amount'] for row in zero] == [Decimal('33.33'), Decimal('33.33'), Decimal('33.34')]
        rejects(lambda: repayment_schedule(Decimal('100.00'), Decimal(0), 4, 'Quarterly', date(2026, 1, 31)),
                'whole periods')
        print('PASS financing principal reconciliation, month-end dates and paid-row regeneration guard')

        contract.submit()
        unit.assigned_contract = contract.name
        unit.save()
        monthly = insert('Billing Model', billing_model_name='Monthly fixed plus distance',
                         haulage_contract=contract.name, billing_type='Monthly Fixed + Variable',
                         variable_basis='Per-KM Rate x KM Travelled', variable_per_km_rate=15,
                         fixed_cost_components=[{'component_type': 'Other', 'source': 'Manual Entry', 'amount': 100}])
        for departure, cancelled in [('2026-11-15 10:00:00', False), ('2026-11-16 10:00:00', True),
                                     ('2026-12-01 00:00:00', False)]:
            movement = insert('Dispatch Trip', fleet_unit=unit.name, billing_model=monthly.name,
                              haulage_contract=contract.name, opening_odometer=5, closing_odometer=25,
                              actual_departure=departure)
            movement.submit()
            if cancelled:
                movement.cancel()
        review = insert('Monthly Billing Review', billing_model=monthly.name, fleet_unit=unit.name,
                        billing_month='2026-11-01')
        assert review.trip_count == 1 and review.distance_km == 20
        assert review.fixed_amount == 100 and review.variable_amount == 300 and review.estimated_amount == 400
        rejects(review.submit, 'not submittable')
        incomplete = insert('Dispatch Trip', fleet_unit=unit.name, billing_model=monthly.name,
                            haulage_contract=contract.name, actual_departure='2026-11-02 10:00:00')
        incomplete.submit()
        rejects(review.save, 'odometer')
        print('PASS monthly review eligible trip scope, cancellation, month boundary and missing-distance guard')

        order = insert('Freight Order', customer='C1', order_date='2026-11-01', required_date='2026-11-02',
                       pickup_point='Depot A', cargo_quantity=10, haulage_contract=contract.name, billing_model=model.name)
        rejects(lambda: insert('Dispatch Trip', haulage_order=order.name, customer='C2', fleet_unit=unit.name), 'must match')
        linked = insert('Dispatch Trip', haulage_order=order.name, fleet_unit=unit.name)
        assert linked.customer == 'C1' and linked.billing_model == model.name
        print('PASS trip inheritance and disagreement guard')

        assert not run_report('Open GPS Alerts').rows
        settings.auto_overspeed_alerts = 1
        settings.save()
        event = insert('GPS Ping', fleet_unit=unit.name, ping_timestamp='2026-11-11 12:00:00',
                       latitude=6.45, longitude=3.39, speed_kmh=88)
        alert_entries = run_report('Open GPS Alerts', {'fleet_unit': unit.name}).rows
        assert len(alert_entries) == 1 and alert_entries[0].values['gps_ping'] == event.name
        alert = velora.get_doc('GPS Alert', alert_entries[0].values['name'])
        assert alert.generated_from_ping == event.name
        event.speed_kmh = 25
        rejects(event.save, 'retained as evidence')
        alert.details = 'modified'
        rejects(alert.save, 'cannot be edited')
        alert = velora.get_doc('GPS Alert', alert.name)
        alert.acknowledged = 1
        alert.acknowledged_by = 'Forged actor'
        alert.save()
        assert alert.acknowledged_by == 'Administrator' and alert.acknowledged_at
        alert.acknowledged = 0
        rejects(alert.save, 'cannot be cleared')
        assert not run_report('Open GPS Alerts').rows
        insert('GPS Ping', fleet_unit=unit.name, ping_timestamp='2026-11-11 13:00:00',
               latitude=6.45, longitude=3.39, speed_kmh=80)
        assert velora.get_count('GPS Alert') == 1
        print('PASS automatic overspeed alert, evidence guard and authenticated acknowledgement')

        unit.insurance_expiry = '2026-10-31'
        unit.road_worthiness_expiry = '2026-11-18'
        unit.vehicle_license_expiry = '2027-01-01'
        unit.save()
        compliance = run_report('Fleet Compliance Expiry', {'fleet_unit':unit.name, 'as_of':'2026-11-01'})
        assert {row.values['document']: row.values['status'] for row in compliance.rows} == {
            'Insurance':'Expired','Roadworthiness':'Due Within 30 Days'}
        assert all(row.links['name']['name'] == unit.name for row in compliance.rows)
        xlsx, _ = export_report('Fleet Compliance Expiry', {'as_of':'2026-11-01'})
        assert zipfile.is_zipfile(BytesIO(xlsx))
        print('PASS fleet compliance expiry window, drill-down and XLSX')

        from velora import printing
        from haulage.print_formats import FORMATS, install as install_print_formats

        install_print_formats()
        print_examples = [trip, order, fuel, maintenance, advice]
        for (suffix, title, doctype), example in zip(FORMATS, print_examples, strict=True):
            assert example.doctype == doctype
            html = printing.render(f'haulage-{suffix}', doctype, example.name)
            assert title in html and example.name in html
        dispatch_html = printing.render('haulage-dispatch-sheet', trip.doctype, trip.name)
        assert 'Cancelled' not in dispatch_html
        assert 'Cancelled' in printing.render('haulage-fuel-ticket', fuel.doctype, fuel.name)
        saved = printing.choices_for('Dispatch Trip')[0]
        printing.save({**saved, 'template': saved['template'] + '<p>Local footer</p>'})
        install_print_formats()
        assert 'Local footer' in printing.render('haulage-dispatch-sheet', trip.doctype, trip.name)
        print('PASS all five print formats render and the installer preserves company edits')

        late = insert('Dispatch Trip', fleet_unit=unit.name, actual_departure='2026-11-03 10:00:00',
                      planned_arrival='2026-11-03 12:00:00', actual_arrival='2026-11-03 12:30:00')
        late.submit()
        report = run_report('Dispatch Performance', {'from_date':'2026-11-03', 'to_date':'2026-11-03',
                                                     'fleet_unit':unit.name})
        assert [row.values['arrival_result'] for row in report.rows] == ['Late']
        xlsx, _ = export_report('Dispatch Performance', {'from_date':'2026-11-03', 'to_date':'2026-11-03'})
        assert zipfile.is_zipfile(BytesIO(xlsx))
        late.cancel()
        assert not run_report('Dispatch Performance', {'from_date':'2026-11-03', 'to_date':'2026-11-03'}).rows
        print('PASS dispatch report arrival comparison, cancellation exclusion, and Excel export')

        from haulage.setup_presets import seed_masters
        insert('Trip Type', trip_type_name='Local Delivery', description='Kept local description')
        seed_masters()
        seed_masters()
        assert velora.get_count('Trip Type') == 5
        assert velora.get_count('Fleet Service Category') == 5
        assert velora.get_doc('Trip Type', 'Local Delivery').description == 'Kept local description'
        assert all(row.values['status'] == 'VeloraERP required' for row in run_report('Fleet Chart Template').rows)
        settings.apply_fleet_chart = 1
        rejects(settings.save, 'VeloraERP required')
        print('PASS standalone preset repeat run, existing master protection and optional ERP boundary')
