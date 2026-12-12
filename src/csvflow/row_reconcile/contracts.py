"""Reconciled row state."""
from dataclasses import dataclass
from typing import Any

from csvflow.csv_schema import DataRow
from csvflow.record_scanner import StreamFault


@dataclass(frozen=True)
class RowState:
    inserted: tuple[DataRow, ...]
    replayed: tuple[DataRow, ...]
    conflicts: tuple[StreamFault, ...]
    current: tuple[DataRow, ...]

    def payload(self) -> dict[str, Any]:
        return {
            "inserted": [row.payload() for row in self.inserted],
            "replayed": len(self.replayed),
            "conflicts": [fault.payload() for fault in self.conflicts],
            "current": [row.payload() for row in self.current],
        }


@dataclass(frozen=True)
class RowStats:
    inserted: int
    replayed: int
    conflicts: int
    current: int

    def payload(self):
        return {"inserted": self.inserted, "replayed": self.replayed, "conflicts": self.conflicts, "current": self.current}
