"""Indicative fixed-rate loan schedules for financing review."""
from calendar import monthrange
from decimal import Decimal, ROUND_HALF_UP

from velora.exceptions import ValidationError

FREQUENCIES = {"Monthly": 1, "Quarterly": 3, "Semi-Annually": 6, "Annually": 12}
CENT = Decimal("0.01")


def cents(amount):
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def due_date(start, months):
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return start.replace(year=year, month=month + 1, day=min(start.day, monthrange(year, month + 1)[1]))


def repayment_schedule(principal, annual_rate, tenor, frequency, start):
    step = FREQUENCIES.get(frequency)
    if not step or not 1 <= tenor <= 600 or tenor % step:
        raise ValidationError("Choose a repayment frequency that divides the tenor into whole periods.")
    if principal <= 0 or principal != cents(principal):
        raise ValidationError("Enter a positive principal with at most two decimal places.")
    periods = tenor // step
    rate = annual_rate * step / 1200
    payment = cents(principal * rate / (1 - (1 + rate) ** -periods) if rate else principal / periods)
    balance = principal
    rows = []
    for period in range(1, periods + 1):
        interest = cents(balance * rate)
        repayment = balance if period == periods else payment - interest
        if repayment <= 0 or (period < periods and repayment >= balance):
            raise ValidationError("The principal and tenor cannot be amortised to two decimal places.")
        balance -= repayment
        rows.append({
            "period_number": period, "due_date": due_date(start, period * step),
            "principal_amount": repayment, "interest_amount": interest,
            "total_amount": repayment + interest, "status": "Pending",
        })
    return rows
