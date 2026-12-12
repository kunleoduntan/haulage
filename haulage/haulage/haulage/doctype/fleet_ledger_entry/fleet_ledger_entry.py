"""Keep the legacy evidence register read-only through the document lifecycle."""

from velora import Document
from velora.exceptions import ValidationError


class FleetLedgerEntry(Document):
    def validate(self):
        raise ValidationError("Fleet Ledger Entry is a read-only evidence register.")

    def before_delete(self):
        raise ValidationError("Fleet Ledger Entry is a read-only evidence register.")
