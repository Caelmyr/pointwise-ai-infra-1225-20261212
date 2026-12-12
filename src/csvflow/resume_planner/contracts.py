"""Half-open repair interval."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, order=True)
class ResumeRange:
    start: int
    end: int
    unit: str = "bytes"

    def __post_init__(self):
        if self.start < 0 or self.end < self.start:
            raise ValueError("invalid repair range")

    @property
    def length(self) -> int:
        return self.end - self.start

    def payload(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "unit": self.unit, "length": self.length}


@dataclass(frozen=True)
class ResumePlan:
    ranges: tuple[ResumeRange, ...]
    reason: str

    def payload(self):
        return {"ranges": [item.payload() for item in self.ranges], "reason": self.reason, "total": sum(item.length for item in self.ranges)}
