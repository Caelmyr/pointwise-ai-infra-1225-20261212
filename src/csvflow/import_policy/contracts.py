"""CSV snapshot adoption plan."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ImportPlan:
    mode: str
    active: bool
    complete: bool
    rows: tuple
    gaps: tuple
    repair_ranges: tuple
    digest: str
    strategy: str = "B"

    def payload(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "active": self.active,
            "complete": self.complete,
            "strategy": self.strategy,
            "rows": [row.payload() for row in self.rows],
            "gaps": [fault.payload() for fault in self.gaps],
            "repair_ranges": [item.payload() for item in self.repair_ranges],
            "digest": self.digest,
        }


@dataclass(frozen=True)
class ImportStats:
    mode: str
    row_count: int
    gap_count: int
    repair_bytes: int

    def payload(self):
        return {"mode": self.mode, "row_count": self.row_count, "gap_count": self.gap_count, "repair_bytes": self.repair_bytes}
