"""Strict parsing of one scanner-defined CSV record at a time."""
import csv
from decimal import Decimal, InvalidOperation
import io
import re

from csvflow.record_scanner import CsvRecord, StreamFault

from .contracts import DataRow, SchemaResult


HEADER = ("row_id", "revision", "account", "amount", "note")
ROW_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
ACCOUNT = re.compile(r"^A[0-9]{3,12}$")


def validate_header(values) -> tuple[str, ...]:
    header = tuple(str(value) for value in values)
    if header != HEADER:
        raise ValueError("header-mismatch")
    return header


def _split_quoted_line(line: str):
    """Split one physical CSV line into fields; return None on quote errors."""
    fields = []
    field = []
    index = 0
    length = len(line)
    while index < length:
        char = line[index]
        if char == '"':
            if field:
                return None
            index += 1
            closed = False
            while index < length:
                current = line[index]
                if current == '"':
                    if index + 1 < length and line[index + 1] == '"':
                        field.append('"')
                        index += 2
                        continue
                    closed = True
                    index += 1
                    break
                field.append(current)
                index += 1
            if not closed:
                return None
            if index < length and line[index] != ",":
                return None
            continue
        if char == ",":
            fields.append("".join(field))
            field = []
            index += 1
            continue
        field.append(char)
        index += 1
    fields.append("".join(field))
    return fields


def strict_quote_error(text: str) -> bool:
    """RFC 4180 quote check: quotes only wrap whole fields and double up inside."""
    line = text[:-2] if text.endswith("\r\n") else text[:-1] if text.endswith("\n") else text
    return _split_quoted_line(line) is None


def expand_record(record: CsvRecord):
    """Recover physical lines from a structurally invalid merged record.

    A quote that never closes makes the scanner attach following physical lines
    to one buffer. Expansion keeps every line's absolute range so the first bad
    line is localized and later valid lines are still parsed rather than
    swallowed.
    """
    try:
        text = record.raw.decode("utf-8")
    except UnicodeDecodeError:
        return (record,), (StreamFault(record.start, record.end, "invalid-utf8"),)
    line = text[:-2] if text.endswith("\r\n") else text[:-1] if text.endswith("\n") else text
    if _split_quoted_line(line) is not None:
        return (record,), ()
    pieces = []
    faults = []
    line_start = 0
    raw = record.raw
    for offset, value in enumerate(raw):
        if value != 10:
            continue
        piece = CsvRecord(record.start + line_start,
                          record.start + offset + 1,
                          bytes(raw[line_start:offset + 1]))
        try:
            physical = piece.raw.decode("utf-8")
            body = physical[:-2] if physical.endswith("\r\n") else physical[:-1]
        except UnicodeDecodeError:
            faults.append(StreamFault(piece.start, piece.end, "invalid-utf8"))
        else:
            if _split_quoted_line(body) is None:
                faults.append(StreamFault(piece.start, piece.end, "invalid-csv"))
        pieces.append(piece)
        line_start = offset + 1
    if line_start < len(raw):
        pieces.append(CsvRecord(record.start + line_start, record.end,
                                bytes(raw[line_start:])))
    return tuple(pieces), tuple(faults)


def expand_records(records):
    expanded = []
    faults = []
    seen = set()
    for record in records:
        pieces, piece_faults = expand_record(record)
        expanded.extend(pieces)
        for fault in piece_faults:
            key = (fault.start, fault.end, fault.reason)
            if key not in seen:
                faults.append(fault)
                seen.add(key)
    return tuple(expanded), tuple(faults)


def recover_pending(pending: bytes, position: int):
    """Parse physical lines trapped in scanner pending after an unclosed quote.

    Returns recovered records and faults with absolute byte ranges. A pending
    tail without a terminating LF remains pending and is reported unfinished.
    """
    records = []
    faults = []
    line_start = 0
    for offset, value in enumerate(pending):
        if value != 10:
            continue
        record = CsvRecord(position + line_start, position + offset + 1,
                           bytes(pending[line_start:offset + 1]))
        values, fault = parse_record(record)
        if fault is not None:
            faults.append(fault)
        else:
            records.append(record)
        line_start = offset + 1
    tail = pending[line_start:]
    if tail:
        faults.append(StreamFault(position + line_start,
                                  position + len(pending), "unfinished-record"))
    return tuple(records), tuple(faults), tail, position + line_start


def parse_record(record: CsvRecord) -> tuple[list[str] | None, StreamFault | None]:
    try:
        text = record.raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, StreamFault(record.start, record.end, "invalid-utf8")
    line = text[:-2] if text.endswith("\r\n") else text[:-1] if text.endswith("\n") else text
    if _split_quoted_line(line) is None:
        return None, StreamFault(record.start, record.end, "invalid-csv")
    try:
        values = next(csv.reader(io.StringIO(text, newline="")))
    except csv.Error:
        return None, StreamFault(record.start, record.end, "invalid-csv")
    return values, None


def _row_from_values(values, record):
    if len(values) != 5:
        return None, StreamFault(record.start, record.end, "field-count")
    row_id, revision, account, amount, note = values
    try:
        number = Decimal(amount)
        if not number.is_finite() or number < 0:
            raise ValueError("amount")
        row = DataRow(row_id, int(revision), account, number, note, record.start, record.end)
    except (InvalidOperation, ValueError):
        return None, StreamFault(record.start, record.end, "invalid-row")
    if not ROW_ID.fullmatch(row.row_id) or not ACCOUNT.fullmatch(row.account) or row.revision < 1 or not row.note:
        return None, StreamFault(record.start, record.end, "invalid-row")
    return row, None


def parse_records(records) -> SchemaResult:
    records, expanded_faults = expand_records(records)
    header = None
    rows = []
    faults = list(expanded_faults)
    known = {(f.start, f.end, f.reason) for f in faults}

    def add_fault(fault):
        key = (fault.start, fault.end, fault.reason)
        if key not in known:
            faults.append(fault)
            known.add(key)

    for index, record in enumerate(records):
        values, fault = parse_record(record)
        if fault is not None:
            add_fault(fault)
            continue
        if index == 0:
            try:
                header = validate_header(values)
            except ValueError:
                add_fault(StreamFault(record.start, record.end, "header-mismatch"))
            continue
        row, fault = _row_from_values(values, record)
        if fault is not None:
            add_fault(fault)
            continue
        rows.append(row)
    return SchemaResult(header, tuple(rows), tuple(faults))


def parse_data_records(records) -> SchemaResult:
    """Parse records after a header was consumed in an earlier chunk."""
    records, expanded_faults = expand_records(records)
    rows = []
    faults = list(expanded_faults)
    known = {(f.start, f.end, f.reason) for f in faults}
    for record in records:
        values, fault = parse_record(record)
        if fault is not None:
            key = (fault.start, fault.end, fault.reason)
            if key not in known:
                faults.append(fault)
                known.add(key)
            continue
        row, fault = _row_from_values(values, record)
        if fault is not None:
            faults.append(fault)
            continue
        rows.append(row)
    return SchemaResult(None, tuple(rows), tuple(faults))


def row_signature(row: DataRow) -> tuple:
    return (
        row.row_id,
        row.revision,
        row.account,
        format(row.amount, "f"),
        row.note,
        row.start,
        row.end,
    )
