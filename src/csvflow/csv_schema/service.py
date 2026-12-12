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


def parse_record(record: CsvRecord) -> tuple[list[str] | None, StreamFault | None]:
    try:
        text = record.raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, StreamFault(record.start, record.end, "invalid-utf8")
    try:
        values = next(csv.reader(io.StringIO(text, newline="")))
    except csv.Error:
        return None, StreamFault(record.start, record.end, "invalid-csv")
    return values, None


def parse_records(records) -> SchemaResult:
    header = None
    rows = []
    faults = []
    for index, record in enumerate(records):
        values, fault = parse_record(record)
        if fault is not None:
            faults.append(fault)
            continue
        if index == 0:
            try:
                header = validate_header(values)
            except ValueError:
                faults.append(StreamFault(record.start, record.end, "header-mismatch"))
            continue
        if len(values) != 5:
            faults.append(StreamFault(record.start, record.end, "field-count"))
            continue
        row_id, revision, account, amount, note = values
        try:
            number = Decimal(amount)
            if not number.is_finite() or number < 0:
                raise ValueError("amount")
            row = DataRow(
                row_id,
                int(revision),
                account,
                number,
                note,
                record.start,
                record.end,
            )
        except (InvalidOperation, ValueError):
            faults.append(StreamFault(record.start, record.end, "invalid-row"))
            continue
        if (
            not ROW_ID.fullmatch(row.row_id)
            or not ACCOUNT.fullmatch(row.account)
            or row.revision < 1
            or not row.note
        ):
            faults.append(StreamFault(record.start, record.end, "invalid-row"))
            continue
        rows.append(row)
    return SchemaResult(header, tuple(rows), tuple(faults))


def parse_data_records(records) -> SchemaResult:
    """Parse records after a header was consumed in an earlier chunk."""
    rows = []
    faults = []
    for record in records:
        values, fault = parse_record(record)
        if fault is not None:
            faults.append(fault)
            continue
        if len(values) != 5:
            faults.append(StreamFault(record.start, record.end, "field-count"))
            continue
        row_id, revision, account, amount, note = values
        try:
            number = Decimal(amount)
            if not number.is_finite() or number < 0:
                raise ValueError("amount")
            row = DataRow(row_id, int(revision), account, number, note, record.start, record.end)
        except (InvalidOperation, ValueError):
            faults.append(StreamFault(record.start, record.end, "invalid-row"))
            continue
        if not ROW_ID.fullmatch(row_id) or not ACCOUNT.fullmatch(account) or row.revision < 1 or not note:
            faults.append(StreamFault(record.start, record.end, "invalid-row"))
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
