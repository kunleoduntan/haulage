app_title = "Haulage"
required_velora = ">=1.20.0rc7"

app_hubs = [{'id': 'haulage',
  'title': 'Haulage',
  'blurb': 'Fleet, dispatch and servicing',
  'groups': [{'name': 'Dispatch and trips',
              'doctypes': ['Freight Order',
                           'Dispatch Trip',
                           'Transport Depot',
                           'Route',
                           'Trip Type',
                           'Shipping Line',
                           'Consignee']},
             {'name': 'Fleet and personnel',
              'doctypes': ['Fleet Unit',
                           'Personnel',
                           'Fuel Issue',
                           'Fleet Maintenance Job',
                           'Fleet Service Category',
                           'Tyre',
                           'Damage Claim']},
             {'name': 'Commercial and financial preparation',
              'doctypes': ['Fleet Service Agreement',
                           'Billing Model',
                           'Rate Card',
                           'Monthly Billing Review',
                           'Fleet Financing Facility',
                           'Client Payment Advice',
                           'Personnel Advance',
                           'Personnel Advance Retirement',
                           'Fleet Payment Voucher',
                           'Fleet Ledger Entry']},
             {'name': 'Telematics and settings',
              'doctypes': ['GPS Ping', 'GPS Alert', 'Fleet Operations Settings']},
             {'name': 'Operating reports',
              'reports': ['Haulage Fleet Status',
                          'Haulage Trip Status',
                          'Haulage Fuel Cost by Unit',
                          'Haulage Maintenance Cost by Unit',
                          'Haulage Damage Claims by Status',
                          'Haulage GPS Speed Review',
                          'Open GPS Alerts',
                          'Fleet Compliance Expiry', 'Dispatch Performance', 'Fleet Chart Template']}],
  'overview': [{'id': 'haulage-fleet',
                'kind': 'count',
                'target': 'Fleet Unit',
                'label': 'Fleet units',
                'operation': 'count'},
               {'id': 'haulage-trips',
                'kind': 'metric',
                'target': 'Dispatch Trip',
                'label': 'Submitted trips',
                'operation': 'count',
                'unit': 'trips',
                'description': 'Trips with active submissions',
                'submitted_only': True}]}]

after_install = "haulage.setup_presets.install"

# Role catalogue shown in Roles and the role matrix (the same reviewed list that after_install registers).
app_roles = [{"name": _n, "description": _d} for _n, _d in __import__("json").loads(
    (__import__("pathlib").Path(__file__).parent / "presets" / "roles.json").read_text(encoding="utf-8")).items()]

# Industry chart pack for Migration Centre > Chart packs; a missing standard parent account is rebuilt automatically.
erp_chart_packs = ["chart_packs/chart_pack.json"]

pg_objects = [
    {
        "name": "haulage_dispatch_reporting_indexes",
        "description": "Support submitted dispatch date ranges and monthly billing lookups.",
        "sql": [
            "CREATE INDEX IF NOT EXISTS ix_haulage_dispatch_active_departure "
            "ON tab_dispatch_trip (actual_departure) WHERE docstatus = 1",
            "CREATE INDEX IF NOT EXISTS ix_haulage_dispatch_billing_scope "
            "ON tab_dispatch_trip (haulage_contract, fleet_unit, billing_model, actual_departure) "
            "WHERE docstatus = 1",
        ],
    }
]

from .migration_setup import MIGRATION_CENTRE as migration_centre
