"""Reader-facing CSV snapshot."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ExportView:
    lease_id: str
    session_id: str
    generation: int
    complete: bool
    gaps: tuple[dict, ...]
    rows: tuple

    def payload(self):
        return {
            "lease_id": self.lease_id,
            "session_id": self.session_id,
            "generation": self.generation,
            "complete": self.complete,
            "gaps": list(self.gaps),
            "rows": [row.payload() for row in self.rows],
        }


@dataclass(frozen=True)
class ExportStats:
    generation: int
    complete: bool
    row_count: int
    gap_count: int

    def payload(self):
        return {"generation": self.generation, "complete": self.complete, "row_count": self.row_count, "gap_count": self.gap_count}
