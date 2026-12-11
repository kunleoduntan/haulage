"""Server-side calculations for native Haulage records."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import isfinite

from velora import Document, get_aggregate, get_count, get_doc, get_list, new_doc
from velora.exceptions import ValidationError
from velora.permissions import get_session

from .amortisation import repayment_schedule


def number(value, label="Amount"):
    try:
        result = Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError(f"{label} must be numeric.") from exc
    if not result.is_finite() or result < 0:
        raise ValidationError(f"{label} must be finite and non-negative.")
    return result


def money(value):
    return value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def as_date(value):
    return date.fromisoformat(str(value)[:10])


def setting(field):
    # Controllers use these company-wide thresholds during validation. The
    # settings record itself is managed separately by System Managers.
    values = get_list("Fleet Operations Settings", filters={"name": "Fleet Operations Settings"},
                      fields=[field], limit=1, ignore_permissions=True)
    return values[0][field] if values else None


def difference(start, end, label):
    if start is None or end is None:
        return None
    result = number(end, label) - number(start, label)
    if result < 0:
        raise ValidationError(f"{label} cannot be below its opening value.")
    return float(result)


def charge(model_name, distance, quantity):
    if not model_name:
        return None
    model = get_doc("Billing Model", model_name)
    if model.billing_type in ("Monthly Fixed + Variable", "Custom Formula"):
        return None
    rate = number(model.rate_amount, "Billing rate")
    if model.fuel_index_adjustable and model.rate_card:
        card = get_doc("Rate Card", model.rate_card)
        if card.fuel_index_enabled:
            baseline = number(card.baseline_fuel_price, "Baseline fuel price")
            current = number(setting("current_fuel_price"), "Reference fuel price")
            if not baseline or not current:
                raise ValidationError("Enter positive baseline and current fuel prices for indexed billing.")
            sensitivity = number(card.fuel_index_sensitivity_percent, "Fuel index sensitivity")
            rate *= 1 + (current / baseline - 1) * sensitivity / 100
            if rate < 0:
                raise ValidationError("The configured fuel adjustment produces a negative billing rate.")
    if model.billing_type == "Per KM":
        return None if distance is None else money(rate * number(distance, "Distance"))
    if model.billing_type == "Per Tonne/Load":
        return None if quantity is None else money(rate * number(quantity, "Cargo quantity"))
    return money(rate)


class FleetOperationsSettings(Document):
    def validate(self):
        if self.name != "Fleet Operations Settings":
            raise ValidationError("Use Fleet Operations Settings as the record name.")
        number(self.speed_limit_kmh, "Speed assessment limit")
        for field in ("current_fuel_price", "default_axle_load_limit_kg", "insurance_escalation_threshold"):
            number(self.get(field), field.replace("_", " ").capitalize())
        if self.apply_fleet_chart:
            from .setup_presets import apply_chart

            apply_chart()
            self.apply_fleet_chart = 0


class FleetUnit(Document):
    def validate(self):
        if self.ownership_type == "Financed" and not self.financing_facility:
            raise ValidationError("Select the financing facility for the financed unit.")
        third_party = self.ownership_type in ("Leased", "Third-Party Partner")
        if third_party and not self.vehicle_owner:
            raise ValidationError("Enter the lease provider or third-party fleet owner.")
        if not third_party:
            self.revenue_share_percent = None


class FleetServiceAgreement(Document):
    def validate(self):
        if self.contract_period_from and self.contract_period_to:
            end = as_date(self.contract_period_to)
            if end <= as_date(self.contract_period_from):
                raise ValidationError("Contract end must be after the start date.")
            if self.status not in (None, "Draft", "Terminated"):
                today = date.today()
                notice = self.auto_renewal_reminder_days
                reminder = timedelta(days=int(number(90 if notice is None else notice, "Reminder days")))
                self.status = "Expired" if today > end else "Expiring Soon" if today >= end - reminder else "Active"
        if self.contract_type == "Dedicated Fleet - Financed" and not self.financing_facility:
            raise ValidationError("Select the financing facility for the financed agreement.")


class BillingModel(Document):
    def validate(self):
        if self.billing_type in ("Per KM", "Per Trip (Flat)", "Per Tonne/Load"):
            if not number(self.rate_amount, "Billing rate"):
                raise ValidationError("Enter a positive rate for this billing model.")
        if self.billing_type == "Monthly Fixed + Variable":
            if not self.fixed_cost_components or not self.variable_basis:
                raise ValidationError("Enter fixed cost components and a variable billing basis.")
            if self.variable_basis in ("Per-KM Rate x KM Travelled", "Blend of Per-KM and Actual Recharge"):
                if not number(self.variable_per_km_rate, "Variable rate"):
                    raise ValidationError("Enter a positive variable per-kilometre rate.")
        if self.billing_type == "Custom Formula" and not self.custom_formula:
            raise ValidationError("Enter the source formula for review.")
        if self.is_default:
            filters = [["haulage_contract", "=", self.haulage_contract], ["is_default", "=", 1]]
            if self.name:
                filters.append(["name", "!=", self.name])
            if get_list("Billing Model", filters=filters, fields=["name"], limit=1):
                raise ValidationError("This agreement already has a default billing model.")


class FreightOrder(Document):
    def validate(self):
        cargo = number(self.cargo_quantity, "Cargo quantity")
        drops = sum(number(row.cargo_quantity, "Drop quantity") for row in self.drop_points)
        if drops > cargo:
            raise ValidationError("Drop quantities exceed the order cargo quantity.")
        if self.billing_model and self.haulage_contract:
            if get_doc("Billing Model", self.billing_model).haulage_contract != self.haulage_contract:
                raise ValidationError("Choose a billing model for the freight order agreement.")
        if self.order_date and self.required_date and as_date(self.required_date) < as_date(self.order_date):
            raise ValidationError("Required date cannot precede the order date.")
        route = None
        if self.preferred_route:
            route = get_doc("Route", self.preferred_route)
        self.estimated_revenue = charge(self.billing_model, route.standard_distance_km if route else None, self.cargo_quantity)


class DispatchTrip(Document):
    def validate(self):
        if self.haulage_order:
            order = get_doc("Freight Order", self.haulage_order)
            if order.customer and self.customer and order.customer != self.customer:
                raise ValidationError("The trip customer must match the freight order.")
            if order.haulage_contract and self.haulage_contract and order.haulage_contract != self.haulage_contract:
                raise ValidationError("The trip agreement must match the freight order.")
            self.customer = self.customer or order.customer
            self.haulage_contract = self.haulage_contract or order.haulage_contract
            self.billing_model = self.billing_model or order.billing_model
        if self.billing_model and self.haulage_contract:
            model = get_doc("Billing Model", self.billing_model)
            if model.haulage_contract != self.haulage_contract:
                raise ValidationError("Choose a billing model for the trip agreement.")
        self.distance_km = difference(self.opening_odometer, self.closing_odometer, "Closing odometer")
        self.net_weight_kg = difference(self.tare_weight_kg, self.gross_weight_kg, "Gross weight")
        axle_limit = number(setting("default_axle_load_limit_kg"), "Configured load limit")
        self.axle_load_compliant = int(self.net_weight_kg <= axle_limit) if self.net_weight_kg is not None and axle_limit else None
        self.total_surcharge = money(sum((number(row.amount) for row in self.surcharge_lines if row.approved), Decimal(0)))
        if self.revenue_override:
            if self.revenue_override_amount is None or not (self.revenue_override_reason or "").strip():
                raise ValidationError("Enter the override amount and a reason.")
            self.trip_revenue = money(number(self.revenue_override_amount, "Override amount"))
        else:
            self.trip_revenue = charge(self.billing_model, self.distance_km, self.cargo_quantity)

    def before_submit(self):
        if self.billing_model and not self.revenue_override:
            model = get_doc("Billing Model", self.billing_model)
            if model.billing_type == "Custom Formula":
                raise ValidationError("Custom formula billing requires a verified manual amount and reason for this trip.")


class FuelIssue(Document):
    def validate(self):
        litres = number(self.litres_issued, "Litres issued")
        self.total_cost = money(litres * number(self.rate_per_litre, "Rate per litre"))
        if self.trip and get_doc("Dispatch Trip", self.trip).fleet_unit != self.fleet_unit:
            raise ValidationError("The fuel issue and trip must refer to the same fleet unit.")
        filters = [["fleet_unit", "=", self.fleet_unit], ["docstatus", "=", 1]]
        if self.name:
            filters.append(["name", "!=", self.name])
        if self.fleet_unit:
            count = get_count("Fuel Issue", filters=filters)
            prior = get_aggregate("Fuel Issue", ["litres_issued"], filters=filters)["litres_issued"] if count else 0
            self.consumption_anomaly_flag = int(bool(prior) and litres > number(prior) / count * Decimal("1.5"))
        else:
            self.consumption_anomaly_flag = 0


class FleetMaintenanceJob(Document):
    def validate(self):
        parts_cost = Decimal(0)
        for row in self.parts_used:
            row.total_cost = money(number(row.quantity, "Part quantity") * number(row.unit_cost, "Part cost"))
            parts_cost += row.total_cost
        self.parts_cost = money(parts_cost)
        self.labour_cost = money(number(self.labour_hours, "Labour hours") * number(self.labour_rate, "Labour rate"))
        self.total_cost = self.parts_cost + self.labour_cost
        self.downtime_hours = None
        if self.start_date and self.completion_date:
            days = (as_date(self.completion_date) - as_date(self.start_date)).days
            if days < 0:
                raise ValidationError("Completion date cannot precede maintenance start.")
            self.downtime_hours = days * 24


class Personnel(Document):
    def validate(self):
        if self.engagement_type == "Employed" and not self.employee:
            raise ValidationError("Enter the employee reference for employed personnel.")
        if self.engagement_type == "Contracted/Owner-Operator" and not self.supplier:
            raise ValidationError("Enter the supplier reference for contracted personnel.")


class Tyre(Document):
    def validate(self):
        if self.status == "In Use" and not (self.fleet_unit and self.position):
            raise ValidationError("An in-use tyre requires a fleet unit and position.")
        self.km_covered = difference(self.install_odometer, self.remove_odometer, "Removal odometer")


class DamageClaim(Document):
    def validate(self):
        estimate = number(self.approved_value, "Claim assessment")
        threshold = number(setting("insurance_escalation_threshold"), "Insurance escalation threshold")
        self.escalate_to_insurance = int(bool(threshold and estimate >= threshold))


class ClientPaymentAdvice(Document):
    def validate(self):
        if self.period_from and self.period_to and as_date(self.period_to) < as_date(self.period_from):
            raise ValidationError("Period end cannot precede period start.")
        self.total_deductions = money(sum((number(row.amount) for row in self.deduction_lines), Decimal(0)))
        self.total_surcharges = money(sum((number(row.amount) for row in self.surcharge_lines if row.approved), Decimal(0)))
        self.net_amount_expected = number(self.gross_amount_invoiced) - self.total_deductions + self.total_surcharges
        self.variance_amount = None
        self.variance_status = None
        if self.actual_amount_received is not None:
            self.variance_amount = money(number(self.actual_amount_received) - self.net_amount_expected)
            if abs(self.variance_amount) < Decimal("0.01"):
                self.variance_status = "Matched"
            elif self.variance_amount < 0:
                self.variance_status = "Under-Received (Investigate)"
            else:
                self.variance_status = "Over-Received (Investigate)"


class FleetFinancingFacility(Document):
    def validate(self):
        units = self.financed_unit_batch
        if len({row.fleet_unit for row in units}) != len(units):
            raise ValidationError("List each financed fleet unit once.")
        if units and self.apportionment_method == "Equal Split Across Units":
            for row in units:
                row.apportionment_percent = 100 / len(units)
        if units and self.apportionment_method == "By Unit Acquisition Cost":
            amounts = [number(row.unit_cost, "Unit acquisition cost") for row in units]
            if any(amount <= 0 for amount in amounts):
                raise ValidationError("Enter a positive acquisition cost for each financed unit.")
            for row, amount in zip(units, amounts):
                row.apportionment_percent = float(amount / sum(amounts) * 100)
        if units and self.apportionment_method == "Manual (per-unit override)":
            total = sum(number(row.apportionment_percent, "Unit share") for row in units)
            if abs(total - 100) > Decimal("0.000001"):
                raise ValidationError("Manual unit shares must add up to 100%.")
        if not self.generate_schedule:
            return
        persisted_rows = get_doc(self.doctype, self.name).repayment_schedule if not self.is_new() else []
        if any(row.status not in (None, "Pending") or row.payment_entry for row in persisted_rows + self.repayment_schedule):
            raise ValidationError("Schedule regeneration requires all rows to be pending and free of payment references.")
        if self.interest_rate is None or not self.start_date:
            raise ValidationError("Enter the annual interest rate and facility start date.")
        rows = repayment_schedule(number(self.principal_amount, "Principal"),
                                  number(self.interest_rate, "Annual interest rate"),
                                  int(self.tenor_months or 0), self.repayment_frequency or "Monthly",
                                  as_date(self.start_date))
        self.set("repayment_schedule", rows)
        self.generate_schedule = 0


class PersonnelAdvanceRetirement(Document):
    def validate(self):
        advance = get_doc("Personnel Advance", self.personnel_advance)
        self.personnel = advance.personnel
        self.trip = advance.trip
        self.fleet_unit = advance.fleet_unit
        self.total_advance_amount = number(advance.amount)
        self.total_retired_amount = money(sum((number(row.amount) for row in self.retirement_lines), Decimal(0)))
        self.variance_amount = self.total_advance_amount - self.total_retired_amount
        self.variance_status = ("Owed by Personnel" if self.variance_amount > 0 else
                                "Owed to Personnel" if self.variance_amount < 0 else "Balanced")


class GPSPing(Document):
    def _has_alert(self):
        return bool(self.name and get_count(
            "GPS Alert", filters={"generated_from_ping": self.name}, ignore_permissions=True
        ))

    def validate(self):
        if not self.is_new() and self._has_alert():
            raise ValidationError("A GPS ping linked to an automatic alert is retained as evidence.")
        for field, low, high in (("latitude", -90, 90), ("longitude", -180, 180),
                                 ("heading_degrees", 0, 360), ("fuel_level_pct", 0, 100)):
            value = self.get(field)
            if value is not None and (not isfinite(value) or not low <= value <= high):
                raise ValidationError(f"{field.replace('_', ' ').capitalize()} is outside its valid range.")
        speed = number(self.speed_kmh, "Speed")
        number(self.odometer_reading, "Odometer")
        if self.heading_degrees == 360:
            self.heading_degrees = 0
        self.assessed_speed_limit = setting("speed_limit_kmh") if self.speed_kmh is not None else None
        self.speed_assessment = "Unassessed"
        if self.assessed_speed_limit:
            self.speed_assessment = "Overspeed" if speed > self.assessed_speed_limit else "Within Limit"


    def after_insert(self):
        if self.speed_assessment == "Overspeed" and setting("auto_overspeed_alerts"):
            alert = new_doc(
                "GPS Alert", fleet_unit=self.fleet_unit, gps_ping=self.name,
                alert_type="Overspeed", alert_time=self.ping_timestamp,
                details=f"Recorded speed {self.speed_kmh:g} km/h exceeded the configured threshold "
                        f"of {self.assessed_speed_limit} km/h.",
            )
            alert.flags.from_gps_capture = True
            alert.insert(ignore_permissions=True)

    def before_delete(self):
        if self._has_alert():
            raise ValidationError("A GPS ping linked to an automatic alert is retained as evidence.")


class GPSAlert(Document):
    def validate(self):
        old = self._old or {}
        generated_ping = old.get("generated_from_ping")
        if self.is_new() and getattr(self.flags, "from_gps_capture", False):
            generated_ping = self.gps_ping
        self.generated_from_ping = generated_ping
        if generated_ping and old:
            evidence = ("fleet_unit", "gps_ping", "alert_type", "alert_time", "details", "trip")
            if any(self.get(field) != old.get(field) for field in evidence):
                raise ValidationError("Automatic alert evidence cannot be edited.")
        if self.gps_ping and get_doc("GPS Ping", self.gps_ping, ignore_permissions=bool(generated_ping)).fleet_unit != self.fleet_unit:
            raise ValidationError("The GPS ping must belong to the alert fleet unit.")
        if self.trip and get_doc("Dispatch Trip", self.trip).fleet_unit != self.fleet_unit:
            raise ValidationError("The dispatch trip must belong to the alert fleet unit.")
        if old.get("acknowledged"):
            if not self.acknowledged:
                raise ValidationError("A recorded acknowledgement cannot be cleared.")
            self.acknowledged_by = old.get("acknowledged_by")
            self.acknowledged_at = old.get("acknowledged_at")
        else:
            self.acknowledged_by = get_session().user if self.acknowledged else None
            self.acknowledged_at = datetime.utcnow() if self.acknowledged else None

    def before_delete(self):
        if self.generated_from_ping or self.acknowledged:
            raise ValidationError("Automatic or acknowledged GPS alerts are retained as evidence.")


class MonthlyBillingReview(Document):
    def validate(self):
        if not all((self.billing_model, self.fleet_unit, self.billing_month)):
            raise ValidationError("Select a billing model, fleet unit and billing month.")
        start = as_date(self.billing_month)
        if start.day != 1:
            raise ValidationError("Enter the first day of the billing month.")
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        model = get_doc("Billing Model", self.billing_model)
        if model.billing_type != "Monthly Fixed + Variable" or model.variable_basis != "Per-KM Rate x KM Travelled":
            raise ValidationError("Billing review supports monthly fixed charges plus per-kilometre billing.")
        contract = get_doc("Fleet Service Agreement", model.haulage_contract)
        if as_date(contract.contract_period_from) > start or as_date(contract.contract_period_to) < end - timedelta(days=1):
            raise ValidationError("The agreement must cover the full billing month.")
        if contract.docstatus != 1 or contract.status == "Terminated":
            raise ValidationError("A submitted service agreement is required.")
        unit = get_doc("Fleet Unit", self.fleet_unit)
        if unit.assigned_contract != contract.name:
            raise ValidationError("Assign the fleet unit to this agreement before calculating fixed charges.")
        if not model.fixed_cost_components or any(row.source != "Manual Entry" for row in model.fixed_cost_components):
            raise ValidationError("Enter all fixed cost components as manual contractual amounts.")
        filters = [
            ["haulage_contract", "=", contract.name], ["fleet_unit", "=", self.fleet_unit],
            ["billing_model", "=", model.name], ["docstatus", "=", 1],
            ["actual_departure", ">=", datetime.combine(start, datetime.min.time())],
            ["actual_departure", "<", datetime.combine(end, datetime.min.time())],
        ]
        if get_count("Dispatch Trip", filters=filters + [["distance_km", "is", "not set"]]):
            raise ValidationError("Record odometer readings on each eligible trip before calculating billing.")
        self.haulage_contract = contract.name
        self.trip_count = get_count("Dispatch Trip", filters=filters)
        self.distance_km = get_aggregate("Dispatch Trip", ["distance_km"], filters=filters)["distance_km"] or 0
        self.fixed_amount = money(sum((number(row.amount) for row in model.fixed_cost_components), Decimal(0)))
        self.variable_amount = money(number(self.distance_km) * number(model.variable_per_km_rate))
        self.estimated_amount = self.fixed_amount + self.variable_amount


class FleetPaymentVoucher(Document):
    def validate(self):
        if self.settle_existing:
            raise ValidationError("Settlement requires the VeloraERP payment integration.")
        if self.is_multi_line:
            if not self.expense_lines:
                raise ValidationError("Enter at least one expense line for a split payment.")
            amounts = [number(row.amount, "Expense line amount") for row in self.expense_lines]
            if any(amount == 0 for amount in amounts):
                raise ValidationError("Every expense line must have a positive amount.")
            self.amount = money(sum(amounts, Decimal(0)))
        elif not (self.fleet_unit and self.payment_purpose and number(self.amount)):
            raise ValidationError("Enter a fleet unit, payment purpose and positive amount.")


class PersonnelAdvance(Document):
    def validate(self):
        amount = number(self.amount, "Requested advance")
        if not amount:
            raise ValidationError("Enter a positive advance amount.")
        self.retired_amount = None
        self.outstanding_amount = None
