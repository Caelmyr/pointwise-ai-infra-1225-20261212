"""Persistent CSV state records."""
from dataclasses import dataclass
from typing import Any

from csvflow.csv_schema import DataRow


class StoreError(ValueError):
    pass


@dataclass(frozen=True)
class StreamState:
    session_id: str
    pending: bytes
    position: int
    quoted: bool
    quote_pending: bool
    revision: int
    strategy: str = "B"

    def payload(self):
        return {
            "session_id": self.session_id,
            "pending_hex": self.pending.hex(),
            "position": self.position,
            "quoted": self.quoted,
            "quote_pending": self.quote_pending,
            "revision": self.revision,
            "strategy": self.strategy,
        }


@dataclass(frozen=True)
class Snapshot:
    generation: int
    session_id: str
    complete: bool
    digest: str
    gaps: tuple[dict, ...]
    rows: tuple[DataRow, ...]

    def payload(self, include_rows=False):
        result = {
            "generation": self.generation,
            "session_id": self.session_id,
            "complete": self.complete,
            "digest": self.digest,
            "gaps": list(self.gaps),
            "row_count": len(self.rows),
        }
        if include_rows:
            result["rows"] = [row.payload() for row in self.rows]
        return result


@dataclass(frozen=True)
class Lease:
    lease_id: str
    session_id: str
    generation: int

    def payload(self):
        return {"lease_id": self.lease_id, "session_id": self.session_id, "generation": self.generation}


@dataclass(frozen=True)
class RepairFragment:
    start: int
    end: int
    data: bytes

    @property
    def length(self) -> int:
        return self.end - self.start

    def payload(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "length": self.length, "data_hex": self.data.hex()}
