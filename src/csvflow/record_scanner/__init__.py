"""Incremental multiline CSV record scanning."""
from .contracts import CsvRecord, ScanSnapshot, StreamFault
from .scanner import MultilineCsvScanner
from .service import last_end, record_contains, record_count, record_ranges, scan_chunks, span_length

__all__ = [
    "CsvRecord",
    "MultilineCsvScanner",
    "ScanSnapshot",
    "StreamFault",
    "scan_chunks",
    "record_ranges",
    "record_count",
    "last_end",
    "record_contains",
    "span_length",
]
