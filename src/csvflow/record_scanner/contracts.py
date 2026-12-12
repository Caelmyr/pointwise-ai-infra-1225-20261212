"""Raw CSV records and quote-aware checkpoints."""
from dataclasses import dataclass
from typing import Any


MAX_RECORD_BYTES = 262144


@dataclass(frozen=True)
class CsvRecord:
    start: int
    end: int
    raw: bytes

    def payload(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "length": len(self.raw)}


@dataclass(frozen=True)
class StreamFault:
    start: int
    end: int
    reason: str

    def payload(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "reason": self.reason}


@dataclass(frozen=True)
class ScanSnapshot:
    pending: bytes
    position: int
    quoted: bool
    quote_pending: bool
    fatal: bool = False

    def payload(self) -> dict[str, Any]:
        return {
            "pending_hex": self.pending.hex(),
            "position": self.position,
            "quoted": self.quoted,
            "quote_pending": self.quote_pending,
            "fatal": self.fatal,
            "pending_size": len(self.pending),
        }
