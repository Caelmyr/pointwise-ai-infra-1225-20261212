"""Chunk helpers for CSV scanning."""
from .contracts import CsvRecord, StreamFault
from .scanner import MultilineCsvScanner


def scan_chunks(data: bytes, width: int):
    scanner = MultilineCsvScanner()
    records = []
    faults = []
    for cursor in range(0, len(data), width):
        part_records, part_faults = scanner.feed(data[cursor:cursor + width])
        records.extend(part_records)
        faults.extend(part_faults)
    state = scanner.snapshot()
    if state.pending:
        faults.append(StreamFault(
            state.position,
            state.position + len(state.pending),
            "unfinished-record",
        ))
    return tuple(records), tuple(faults), state


def record_ranges(records) -> tuple[tuple[int, int], ...]:
    return tuple((record.start, record.end) for record in records)


def record_count(records) -> int:
    return len(records)


def last_end(records) -> int:
    return records[-1].end if records else 0


def span_length(record) -> int:
    return record.end - record.start


def record_contains(record, offset) -> bool:
    return record.start <= offset < record.end
