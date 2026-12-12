"""Permission-aware exception queues for fleet operations."""
from datetime import date, datetime, time, timedelta

from velora import get_list
from velora.exceptions import ValidationError
from velora.reporting.model import Column, ReportBuilder


def records(doctype, fields, filters):
    cursor = None
    while True:
        conditions = filters if cursor is None else [*filters, ["name", ">", cursor]]
        page = get_list(doctype, fields=fields, filters=conditions, order_by="name asc", limit=500)
        yield from page
        if len(page) < 500:
            return
        cursor = page[-1]["name"]


def open_gps_alerts(filters):
    report = ReportBuilder("Open GPS Alerts", [
        Column("name", "Alert", "Link"), Column("fleet_unit", "Fleet Unit", "Link"),
        Column("alert_type", "Alert Type"), Column("alert_time", "Recorded At", "Datetime"),
        Column("gps_ping", "GPS Ping", "Link"), Column("details", "Details"),
    ])
    conditions = [["acknowledged", "=", 0]]
    if filters.get("fleet_unit"):
        conditions.append(["fleet_unit", "=", filters["fleet_unit"]])
    for row in records("GPS Alert", [c.fieldname for c in report.columns], conditions):
        links = {"name": {"doctype": "GPS Alert", "name": row["name"]},
                 "fleet_unit": {"doctype": "Fleet Unit", "name": row["fleet_unit"]}}
        if row["gps_ping"]:
            links["gps_ping"] = {"doctype": "GPS Ping", "name": row["gps_ping"]}
        report.row(row, links=links)
    return report


def fleet_compliance_expiry(filters):
    reference = date.fromisoformat(str(filters.get("as_of") or date.today()))
    through = reference + timedelta(days=30)
    report = ReportBuilder("Fleet Compliance Expiry", [
        Column("name", "Fleet Unit", "Link"), Column("plate_number", "Plate Number"),
        Column("document", "Document"), Column("expiry", "Expiry Date", "Date"),
        Column("status", "Status"),
    ], subtitle=f"Expired or due through {through.isoformat()}, assessed on {reference.isoformat()}")
    base_filters = []
    if filters.get("fleet_unit"):
        base_filters.append(["name", "=", filters["fleet_unit"]])
    for field, label in (("insurance_expiry", "Insurance"),
                         ("road_worthiness_expiry", "Roadworthiness"),
                         ("vehicle_license_expiry", "Vehicle licence")):
        conditions = [*base_filters, [field, "<=", through]]
        for unit in records("Fleet Unit", ["name", "plate_number", field], conditions):
            report.row({
                "name": unit["name"], "plate_number": unit["plate_number"], "document": label,
                "expiry": unit[field], "status": "Expired" if unit[field] < reference else "Due Within 30 Days",
            }, links={"name": {"doctype": "Fleet Unit", "name": unit["name"]}})
    return report


def dispatch_performance(filters):


    lower, upper = (date.fromisoformat(str(filters[key])) for key in ("from_date", "to_date"))
    if lower > upper:
        raise ValidationError("From Date must be on or before To Date.")
    report = ReportBuilder("Dispatch Performance", [
        Column("name", "Dispatch Trip", "Link"), Column("fleet_unit", "Fleet Unit", "Link"),
        Column("trip_status", "Trip Status"), Column("actual_departure", "Actual Departure", "Datetime"),
        Column("planned_arrival", "Planned Arrival", "Datetime"),
        Column("actual_arrival", "Actual Arrival", "Datetime"), Column("distance_km", "Distance (km)", "Float"),
        Column("arrival_result", "Arrival Result"),
    ])
    conditions = [
        ["docstatus", "=", 1],
        ["actual_departure", ">=", datetime.combine(lower, time.min)],
        ["actual_departure", "<=", datetime.combine(upper, time.max)],
    ]
    if filters.get("fleet_unit"):
        conditions.append(["fleet_unit", "=", filters["fleet_unit"]])
    fields = [column.fieldname for column in report.columns if column.fieldname != "arrival_result"]
    for trip in records("Dispatch Trip", fields, conditions):
        planned, actual = trip["planned_arrival"], trip["actual_arrival"]
        if actual is None:
            trip["arrival_result"] = "Arrival Not Recorded"
        elif planned is None:
            trip["arrival_result"] = "Plan Not Recorded"
        else:
            trip["arrival_result"] = "Late" if actual > planned else "On Time"
        report.row(trip, links={
            "name": {"doctype": "Dispatch Trip", "name": trip["name"]},
            "fleet_unit": {"doctype": "Fleet Unit", "name": trip["fleet_unit"]},
        })
    return report
