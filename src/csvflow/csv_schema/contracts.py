"""Validated ledger rows."""
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from typing import Any

from csvflow.record_scanner import StreamFault


@dataclass(frozen=True)
class DataRow:
    row_id: str
    revision: int
    account: str
    amount: Decimal
    note: str
    start: int
    end: int

    @property
    def identity(self):
        return self.row_id, self.revision

    def payload(self) -> dict[str, Any]:
        return {
            "row_id": self.row_id,
            "revision": self.revision,
            "account": self.account,
            "amount": format(self.amount.normalize(), "f"),
            "note": self.note,
            "start": self.start,
            "end": self.end,
            "content_digest": sha256(
                f"{self.row_id}:{self.revision}:{self.account}:{self.amount}:{self.note}".encode()
            ).hexdigest(),
        }


@dataclass(frozen=True)
class SchemaResult:
    header: tuple[str, ...] | None
    rows: tuple[DataRow, ...]
    faults: tuple[StreamFault, ...]

    def payload(self) -> dict[str, Any]:
        return {
            "header": None if self.header is None else list(self.header),
            "rows": [row.payload() for row in self.rows],
            "faults": [fault.payload() for fault in self.faults],
        }
