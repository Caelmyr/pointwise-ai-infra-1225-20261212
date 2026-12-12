"""Chunk and restart invariance probes."""
import random

from csvflow.csv_schema import parse_records
from csvflow.fixtures import ROW2_BAD, sample_stream
from csvflow.record_scanner import MultilineCsvScanner


def parse(data, width):
    scanner = MultilineCsvScanner()
    records = []
    for cursor in range(0, len(data), width):
        recs, _ = scanner.feed(data[cursor:cursor + width])
        records.extend(recs)
    parsed = parse_records(records)
    return parsed, sorted(
        (r.row_id, r.revision, str(r.amount), r.note, r.start, r.end) for r in parsed.rows
    )


def parse_random_widths(data, seed):
    rng = random.Random(seed)
    scanner = MultilineCsvScanner()
    records = []
    cursor = 0
    while cursor < len(data):
        width = rng.randint(1, 7)
        recs, _ = scanner.feed(data[cursor:cursor + width])
        records.extend(recs)
        cursor += width
    parsed = parse_records(records)
    return sorted(
        (r.row_id, r.revision, str(r.amount), r.note, r.start, r.end) for r in parsed.rows
    )


def _signature(rows):
    return sorted(
        (r.row_id, r.revision, str(r.amount), r.note, r.start, r.end) for r in rows
    )


def replay_probe(seed=41, turns=16):
    data = sample_stream(False)
    whole = parse(data, len(data))[1]
    one = parse(data, 1)[1]
    five = parse(data, 5)[1]
    random_cuts = tuple(parse_random_widths(data, seed + offset) for offset in range(turns))
    cut = data.index("第一行".encode()) + 2
    first = MultilineCsvScanner()
    initial, _ = first.feed(data[:cut])
    second = MultilineCsvScanner.restore(first.snapshot())
    rest, _ = second.feed(data[cut:])
    restart = parse_records((*initial, *rest))
    restart_sig = _signature(restart.rows)
    all_cuts_match = all(sig == whole for sig in random_cuts)
    # CRLF boundary must be retained and quoted LF must stay inside the field.
    crlf_scanner = MultilineCsvScanner()
    crlf_records, _ = crlf_scanner.feed(data)
    crlf_ok = all(rec.raw.endswith(b"\n") for rec in crlf_records)
    quote_ok = '第二行 "引号"' in restart.rows[-1].note
    return {
        "seed": seed,
        "turns": turns,
        "row_count": len(whole),
        "whole_one_equal": whole == one,
        "whole_five_equal": whole == five,
        "random_cuts_equal": all_cuts_match,
        "restart_equal": whole == restart_sig,
        "crlf_preserved": crlf_ok,
        "paired_quotes_preserved": quote_ok,
        "all_checks": whole == one == five == restart_sig and all_cuts_match and crlf_ok and quote_ok,
    }


def strategy_repair_probe(workbench, strategy):
    """Drive one bad batch through publish, gap policy, repair and re-publish."""
    import base64

    bad = sample_stream(True)
    session_id = f"probe-{strategy}"
    workbench.start(session_id, strategy=strategy)
    feed = workbench.feed(session_id, bad, 5)
    first = workbench.publish(session_id)
    first_lease = workbench.lease(session_id) if first["snapshot"] is not None else None
    replacement = ROW2_BAD.replace(b"nope", b"2.00")
    if strategy == "A":
        expected_range = (63, 88)
        workbench.repair(session_id, 63, 88, base64.b64encode(replacement).decode())
    else:
        expected_range = (63, 137)
        workbench.repair(
            session_id, 63, 137,
            base64.b64encode(replacement + bad[88:]).decode(),
        )
    final = workbench.publish(session_id)
    final_lease = workbench.lease(session_id)
    return {
        "strategy": strategy,
        "faults": feed["faults"],
        "first_plan": first["plan"],
        "first_lease": first_lease,
        "expected_repair_range": expected_range,
        "final_snapshot_complete": final["snapshot"]["complete"],
        "final_lease_rows": [row["row_id"] for row in final_lease["rows"]],
        "old_lease_preserved": (
            None if first_lease is None
            else workbench.read_lease(first_lease["lease_id"])["generation"] == first_lease["generation"]
        ),
    }
