"""Application service joining scanner, schema, snapshots, and leases."""
import base64

from csvflow.csv_schema import (
    parse_data_records,
    parse_record,
    parse_records,
    recover_pending,
    validate_header,
)
from csvflow.import_policy import plan_complete_import
from csvflow.import_store import CsvImportStore, StoreError, STRATEGIES
from csvflow.record_scanner import MultilineCsvScanner, ScanSnapshot, StreamFault
from csvflow.resume_planner import ResumeRange, merge_ranges
from csvflow.row_reconcile import reconcile_rows
from csvflow.snapshot_export import open_lease, read_lease


class Workbench:
    def __init__(self, database=":memory:"):
        self.store = CsvImportStore(database)

    def close(self): self.store.close()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    def start(self, session_id, strategy="B"):
        state = self.store.state(session_id)
        if state is None:
            if strategy not in STRATEGIES:
                raise StoreError("strategy must be 'A' or 'B'")
            state = self.store.checkpoint(
                session_id, b"", 0, False, False, (), (), (), strategy,
            )
        return state.payload()

    def feed(self, session_id, data, width=None):
        if self.store.state(session_id) is None: self.start(session_id)
        state = self.store.state(session_id)
        scanner = MultilineCsvScanner.restore(ScanSnapshot(
            state.pending, state.position, state.quoted, state.quote_pending
        ))
        records = []
        faults = []
        step = len(data) if width is None else width
        for cursor in range(0, len(data), step):
            part, fault = scanner.feed(data[cursor:cursor + step])
            records.extend(part)
            faults.extend(fault)
        if not self.store.header_seen(session_id):
            first = next((rec for rec in records if rec.start == 0), None)
            if first is not None:
                values, error = parse_record(first)
                if error is not None:
                    faults.append(error)
                else:
                    try:
                        validate_header(values)
                    except ValueError:
                        faults.append(StreamFault(first.start, first.end, "header-mismatch"))
                self.store.mark_header(session_id, first)
                records.remove(first)
        parsed = parse_data_records(records)
        faults.extend(parsed.faults)
        snap = scanner.snapshot()
        pending = snap.pending
        position = snap.position
        quoted = snap.quoted
        quote_pending = snap.quote_pending
        incoming_rows = list(parsed.rows)
        if snap.pending and snap.quoted and _pending_is_malformed(snap.pending):
            recovered_records, recovered_faults, tail, tail_position = recover_pending(
                snap.pending, snap.position
            )
            hard_faults = tuple(f for f in recovered_faults if f.reason != "unfinished-record")
            if recovered_records or hard_faults:
                recovered_parsed = parse_data_records(recovered_records)
                faults.extend(hard_faults)
                faults.extend(recovered_parsed.faults)
                records = [*records, *recovered_records]
                incoming_rows.extend(recovered_parsed.rows)
                pending = tail
                position = tail_position
                quoted = False
                quote_pending = False
        reconciled = reconcile_rows(tuple(incoming_rows), self.store.rows(session_id))
        faults.extend(reconciled.conflicts)
        stored = self.store.checkpoint(
            session_id, pending, position, quoted, quote_pending,
            records, _dedupe(faults), reconciled.inserted,
        )
        return {
            "stream": stored.payload(),
            "records": [rec.payload() for rec in records],
            "inserted": [row.payload() for row in reconciled.inserted],
            "replayed": len(reconciled.replayed),
            "faults": [fault.payload() for fault in _dedupe(self.store.faults(session_id))],
        }

    def current_plan(self, session_id):
        state = self.store.state(session_id)
        if state is None:
            raise StoreError("unknown session")
        rows = reconcile_rows(self.store.rows(session_id)).current
        previous = self.store.latest(session_id)
        header_seen = self.store.header_seen(session_id)
        return plan_complete_import(
            True if header_seen else None,
            rows,
            self.store.faults(session_id),
            state.pending,
            state.position,
            "" if previous is None else previous.digest,
            strategy=state.strategy,
        )

    def publish(self, session_id):
        state = self.store.state(session_id)
        if state is None:
            raise StoreError("unknown session")
        plan = self.current_plan(session_id)
        snap = self.store.publish(session_id, plan) if plan.active else None
        return {"plan": plan.payload(), "snapshot": None if snap is None else snap.payload(True)}

    def repair(self, session_id, start, end, data_b64):
        """Replace the bytes of an absolute half-open range within one session."""
        state = self.store.state(session_id)
        if state is None:
            raise StoreError("unknown session")
        if not isinstance(start, int) or not isinstance(end, int):
            raise StoreError("range bounds must be integers")
        if start < 0 or end <= start:
            raise StoreError("repair range must be a non-empty half-open interval")
        try:
            data = base64.b64decode(data_b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise StoreError("data_b64 must be valid base64") from exc
        if len(data) != end - start:
            raise StoreError(
                f"repair length mismatch: range={end - start} bytes, data={len(data)} bytes"
            )
        fragments = self.store.repairs(session_id)
        exact_replay = any(
            fragment.start == start and fragment.end == end and fragment.data == data
            for fragment in fragments
        )
        for fragment in fragments:
            if fragment.start < end and start < fragment.end:
                overlap_start = max(start, fragment.start)
                overlap_end = min(end, fragment.end)
                new_slice = data[overlap_start - start:overlap_end - start]
                old_slice = fragment.data[overlap_start - fragment.start:overlap_end - fragment.start]
                if new_slice != old_slice:
                    raise StoreError(
                        f"repair conflict: range [{start},{end}) overlaps stored repair "
                        f"[{fragment.start},{fragment.end}) with different bytes"
                    )
        records = self.store.records(session_id)
        if not records:
            raise StoreError("no closed records available to repair yet")
        affected = [
            rec for rec in records
            if rec.start < end and start < rec.end
        ]
        if not affected:
            raise StoreError("repair range does not cover any closed record")
        if start != affected[0].start or end != affected[-1].end:
            raise StoreError(
                "repair range must align to closed record boundaries "
                f"[{affected[0].start},{affected[-1].end})"
            )
        if not exact_replay:
            outstanding = self._outstanding_ranges(session_id)
            for record in affected:
                if not any(item.start <= record.start and record.end <= item.end
                           for item in outstanding):
                    raise StoreError(
                        f"record [{record.start},{record.end}) is outside outstanding repair ranges; "
                        "already-complete bytes cannot be rewritten"
                    )
        self.store.save_repair(session_id, start, end, data)
        return self._reprocess(session_id, start, end)

    def _outstanding_ranges(self, session_id):
        state = self.store.state(session_id)
        plan = self.current_plan(session_id)
        targets = [
            ResumeRange(item.start, item.end, item.unit)
            for item in plan.repair_ranges
            if item.end <= state.position
        ]
        repaired = merge_ranges(
            ResumeRange(fragment.start, fragment.end, "bytes")
            for fragment in self.store.repairs(session_id)
        )
        remaining = []
        for target in targets:
            cursor = target.start
            for fragment in repaired:
                if fragment.end <= target.start or fragment.start >= target.end:
                    continue
                if fragment.start > cursor:
                    remaining.append(ResumeRange(cursor, fragment.start, target.unit))
                cursor = max(cursor, fragment.end)
            if cursor < target.end:
                remaining.append(ResumeRange(cursor, target.end, target.unit))
        return merge_ranges(remaining)

    def _assemble_record_bytes(self, session_id, record):
        raw = bytearray(record.raw)
        for fragment in self.store.repairs(session_id):
            if fragment.end <= record.start or fragment.start >= record.end:
                continue
            left = max(0, fragment.start - record.start)
            right = min(record.end - record.start, fragment.end - record.start)
            data_left = max(0, record.start - fragment.start)
            raw[left:right] = fragment.data[data_left:data_left + (right - left)]
        return bytes(raw)

    def _reprocess(self, session_id, touch_start=None, touch_end=None):
        stored = self.store.records(session_id)
        rebuilt = [
            type(record)(record.start, record.end, self._assemble_record_bytes(session_id, record))
            for record in stored
        ]
        parsed = parse_records(rebuilt)
        previous = self.store.rows(session_id)
        rebuilt_spans = {(record.start, record.end) for record in rebuilt}
        retained = tuple(
            row for row in previous
            if (row.start, row.end) not in rebuilt_spans
        )
        reconciled = reconcile_rows(parsed.rows, retained)
        faults = list(parsed.faults)
        faults.extend(reconciled.conflicts)
        self.store.replace_rows_faults(session_id, _dedupe(faults), reconciled.current)
        return self.status(session_id)

    def lease(self, session_id): return open_lease(self.store, session_id).payload()
    def read_lease(self, lease_id): return read_lease(self.store, lease_id).payload()

    def status(self, session_id):
        state = self.store.state(session_id)
        if state is None:
            raise StoreError("unknown session")
        plan = self.current_plan(session_id)
        return {
            "stream": state.payload(),
            "faults": [f.payload() for f in self.store.faults(session_id)],
            "rows": [r.payload() for r in self.store.rows(session_id)],
            "repairs": [f.payload() for f in self.store.repairs(session_id)],
            "repair_ranges": [item.payload() for item in self._outstanding_ranges(session_id)],
            "plan": plan.payload(),
        }


def _dedupe(faults):
    values = {(f.start, f.end, f.reason): f for f in faults}
    return tuple(values[key] for key in sorted(values))


def _pending_is_malformed(pending: bytes) -> bool:
    """True when quoted pending buffer starts with a structurally bad line.

    A legitimate multiline quoted field starts the quoted field exactly at a
    field boundary and leaves the quote open for a later physical line. A quote
    inside an unquoted field or a closed quote followed by content is malformed.
    An opening quote that remains unclosed while later physical lines sit in the
    buffer is also malformed: the following lines must not be swallowed.
    """
    from csvflow.csv_schema.service import _split_quoted_line
    first_lf = pending.find(b"\n")
    if first_lf < 0:
        return False
    line = pending[:first_lf + 1]
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError:
        return True
    body = text[:-2] if text.endswith("\r\n") else text[:-1]
    if _split_quoted_line(body) is not None:
        return False
    for field in body.split(","):
        if not field:
            continue
        if field[0] == '"':
            if field.endswith('"'):
                return True
            # Opening quote at a field boundary with no closing quote. This is a
            # genuine multiline continuation only while no further physical line
            # has been buffered; once later lines exist they must be recovered.
            return pending.find(b"\n", first_lf + 1) >= 0
        if '"' in field:
            return True
    return False


def demo_payload(workbench):
    from csvflow.fixtures import sample_stream
    clean = sample_stream(False)
    bad = sample_stream(True)
    workbench.start("clean")
    feed = workbench.feed("clean", clean, 1)
    published = workbench.publish("clean")
    lease = workbench.lease("clean")
    workbench.start("bad", strategy="B")
    broken = workbench.feed("bad", bad, 3)
    held = workbench.publish("bad")
    return {
        "clean": {
            "rows": len(feed["inserted"]),
            "published": published["snapshot"] is not None,
            "lease_rows": [r["row_id"] for r in lease["rows"]],
        },
        "bad": {
            "faults": broken["faults"],
            "withheld": held["snapshot"] is None,
            "repair": held["plan"]["repair_ranges"],
        },
    }


def policy_demo(workbench, strategy):
    """End-to-end bad-row strategy + absolute-range repair scenario."""
    from csvflow.fixtures import ROW2_BAD, sample_stream

    session_id = f"policy-{strategy}"
    workbench.start(session_id, strategy=strategy)
    workbench.feed(session_id, sample_stream(True), 3)
    first_publish = workbench.publish(session_id)
    first_lease = workbench.lease(session_id) if first_publish["snapshot"] is not None else None
    replacement = ROW2_BAD.replace(b"nope", b"2.00")
    if strategy == "A":
        repair_range = (63, 88)
        status_after = workbench.repair(
            session_id, 63, 88, base64.b64encode(replacement).decode()
        )
    else:
        repair_range = (63, 137)
        status_after = workbench.repair(
            session_id, 63, 137,
            base64.b64encode(replacement + sample_stream(True)[88:]).decode(),
        )
    final_publish = workbench.publish(session_id)
    final_lease = workbench.lease(session_id)
    return {
        "strategy": strategy,
        "first_publish": first_publish["plan"],
        "first_lease": first_lease,
        "repair_range": repair_range,
        "status_after_repair": status_after,
        "final_snapshot": final_publish["snapshot"],
        "final_lease_rows": [row["row_id"] for row in final_lease["rows"]],
    }
