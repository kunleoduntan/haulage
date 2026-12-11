"""Haulage master data scope for the Velora Migration Centre."""
MASTER_DOCTYPES = (
    "Trip Type",
    "Fleet Service Category",
    "Transport Depot",
    "Route",
    "Shipping Line",
    "Consignee",
    "Personnel",
    "Fleet Unit",
    "Tyre",
)

MIGRATION_CENTRE = {
    "masters": list(MASTER_DOCTYPES),
    "setup_order": list(MASTER_DOCTYPES),
    "exclude": [
        "Fleet Operations Settings",
        "Fleet Ledger Entry",
        "GPS Ping",
        "GPS Alert",
        "Monthly Billing Review",
        "Client Payment Advice",
        "Fleet Payment Voucher",
        "Personnel Advance",
        "Personnel Advance Retirement",
        "Fleet Financing Facility",
    ],
}
