"""Validation and comparison helpers for CSV import decisions."""
from decimal import Decimal


def normalize_amount(value):
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError("invalid amount")
    return number.quantize(Decimal("0.01"))


def valid_row_identity(row_id, revision):
    return bool(row_id) and 1 <= int(revision) <= 1_000_000


def compare_row(left, right):
    return {
        "same_id": left.row_id == right.row_id,
        "same_revision": left.revision == right.revision,
        "same_amount": left.amount == right.amount,
        "same_note": left.note == right.note,
    }


def plan_reason(plan):
    if plan.active and plan.complete:
        return "complete"
    if plan.gaps:
        return "gap-present"
    return "withheld"


def plan_rows_sorted(plan):
    return tuple(sorted(plan.rows, key=lambda row: (row.row_id, row.revision)))


def plan_gap_bytes(plan):
    return sum(fault.end - fault.start for fault in plan.gaps)


def plan_repair_bytes(plan):
    return sum(item.length for item in plan.repair_ranges)


def plan_has_rows(plan):
    return bool(plan.rows)


def plan_has_gaps(plan):
    return bool(plan.gaps)


def plan_target_ids(plan):
    return tuple(row.row_id for row in plan_rows_sorted(plan))


def plan_revision_map(plan):
    return {row.row_id: row.revision for row in plan.rows}


def plan_amount_map(plan):
    return {row.row_id: row.amount for row in plan.rows}


def plan_accounts(plan):
    return tuple(sorted({row.account for row in plan.rows}))


def same_targets(left, right):
    return plan_target_ids(left) == plan_target_ids(right)


def first_gap(plan):
    return plan.gaps[0] if plan.gaps else None


def gap_contains(plan, offset):
    return any(fault.start <= offset < fault.end for fault in plan.gaps)


def repair_covers(plan, start, end):
    return any(item.start <= start and item.end >= end for item in plan.repair_ranges)


def plan_fingerprint(plan):
    return f"{plan.mode}:{plan.digest}:{len(plan.rows)}:{len(plan.gaps)}"


def require_rows(plan):
    if not plan.rows:
        raise ValueError("plan has no adopted rows")
    return plan


def require_gap(plan):
    if not plan.gaps:
        raise ValueError("plan has no gap")
    return plan


def row_amount_sum(rows):
    return sum((row.amount for row in rows), Decimal("0"))


def rows_by_account(rows):
    result = {}
    for row in rows:
        result.setdefault(row.account, []).append(row.row_id)
    return {key: tuple(values) for key, values in sorted(result.items())}


def highest_revision(rows):
    return max((row.revision for row in rows), default=0)


def duplicate_row_ids(rows):
    seen = set()
    duplicates = set()
    for row in rows:
        if row.row_id in seen:
            duplicates.add(row.row_id)
        seen.add(row.row_id)
    return tuple(sorted(duplicates))


def row_span(row):
    return (row.start, row.end)


def spans_overlap(left, right):
    return left.start < right.end and right.start < left.end


def validate_spans(rows):
    ordered = sorted(rows, key=lambda row: (row.start, row.end))
    for left, right in zip(ordered, ordered[1:]):
        if spans_overlap(left, right):
            raise ValueError("overlapping row spans")
    return tuple(row_span(row) for row in ordered)


def snapshot_label(plan):
    return f"{plan.mode}-{len(plan.rows)}-{len(plan.gaps)}"


def gap_signature(plan):
    return tuple((fault.start, fault.end, fault.reason) for fault in plan.gaps)


def repair_signature(plan):
    return tuple((item.start, item.end, item.unit) for item in plan.repair_ranges)


def plan_comparison(left, right):
    return {
        "same_digest": left.digest == right.digest,
        "same_targets": same_targets(left, right),
        "same_gaps": gap_signature(left) == gap_signature(right),
        "same_repair": repair_signature(left) == repair_signature(right),
    }


def amount_bounds(rows):
    values = [row.amount for row in rows]
    return (min(values), max(values)) if values else (None, None)


def revision_range(rows):
    values = [row.revision for row in rows]
    return (min(values), max(values)) if values else (None, None)


def row_payloads(rows):
    return tuple(row.payload() for row in rows)


def gap_payloads(plan):
    return tuple(fault.payload() for fault in plan.gaps)


def repair_payloads(plan):
    return tuple(item.payload() for item in plan.repair_ranges)


def final_status(plan):
    return {
        "reason": plan_reason(plan),
        "rows": len(plan.rows),
        "gaps": len(plan.gaps),
        "repair": len(plan.repair_ranges),
        "digest": plan.digest,
    }


def status_is_complete(status):
    return status["reason"] == "complete" and status["gaps"] == 0


def can_publish(plan):
    return plan.active and plan.complete and not plan.gaps


def ensure_publishable(plan):
    if not can_publish(plan):
        raise ValueError("plan cannot be published")
    return plan


def merge_row_maps(*maps):
    result = {}
    for mapping in maps:
        result.update(mapping)
    return result


def current_ids_from_maps(*maps):
    return tuple(sorted(merge_row_maps(*maps)))


def contiguous_spans(spans):
    ordered = sorted(spans)
    return all(left[1] == right[0] for left, right in zip(ordered, ordered[1:]))


def covered_bytes(spans):
    return sum(end - start for start, end in spans)


def gap_spans(start, end, spans):
    result = []
    cursor = start
    for left, right in sorted(spans):
        if left > cursor:
            result.append((cursor, left))
        cursor = max(cursor, right)
    if cursor < end:
        result.append((cursor, end))
    return tuple(result)


def normalize_reason(reason):
    return reason.strip().lower().replace(" ", "-")


def unique_reasons(faults):
    return tuple(sorted({normalize_reason(fault.reason) for fault in faults}))


def fault_offsets(faults):
    return tuple((fault.start, fault.end) for fault in faults)


def faults_overlap(faults):
    values = sorted(fault_offsets(faults))
    return any(left[1] > right[0] for left, right in zip(values, values[1:]))


def merge_row_revisions(rows):
    histories = {}
    for row in rows:
        histories.setdefault(row.row_id, {})[row.revision] = row
    return {key: tuple(value[k] for k in sorted(value)) for key, value in sorted(histories.items())}


def validate_revision_chain(rows):
    for revisions in merge_row_revisions(rows).values():
        values = [row.revision for row in revisions]
        if values != list(range(values[0], values[-1] + 1)):
            return False
    return True


def account_row_counts(rows):
    result = {}
    for row in rows:
        result[row.account] = result.get(row.account, 0) + 1
    return dict(sorted(result.items()))


def note_lengths(rows):
    return {row.row_id: len(row.note) for row in rows}


def utf8_byte_lengths(rows):
    return {row.row_id: len(row.note.encode("utf-8")) for row in rows}


def row_span_lengths(rows):
    return {row.row_id: row.end - row.start for row in rows}


def combined_digest(rows):
    return tuple(sorted(row.payload()["content_digest"] for row in rows))


def plan_row_span_bounds(plan):
    if not plan.rows:
        return (None, None)
    return (min(row.start for row in plan.rows), max(row.end for row in plan.rows))


def plan_fault_count(plan):
    return len(plan.gaps)


def plan_repair_count(plan):
    return len(plan.repair_ranges)


def plan_clean(plan):
    return plan.active and not plan.gaps and not plan.repair_ranges


def plan_mode(plan):
    return plan.mode


def plan_complete_flag(plan):
    return plan.complete


def plan_digest_value(plan):
    return plan.digest


def plan_target_count(plan):
    return len(plan.rows)


def plan_accounts_count(plan):
    return len(plan_accounts(plan))


def plan_amount_total(plan):
    return row_amount_sum(plan.rows)


def plan_revision_bounds(plan):
    return revision_range(plan.rows)


def plan_has_duplicate_ids(plan):
    return bool(duplicate_row_ids(plan.rows))


def plan_span_check(plan):
    return validate_spans(plan.rows)


def plan_note_lines(plan):
    return {row.row_id: row.note.count("\n") + 1 for row in plan.rows}


def plan_utf8_checks(plan):
    return all(row.note.encode("utf-8").decode("utf-8") == row.note for row in plan.rows)


def plan_min_amount(plan):
    return min((row.amount for row in plan.rows), default=None)


def plan_max_amount(plan):
    return max((row.amount for row in plan.rows), default=None)


def plan_first_row(plan):
    return plan_rows_sorted(plan)[0] if plan.rows else None


def plan_last_row(plan):
    return plan_rows_sorted(plan)[-1] if plan.rows else None


def plan_ranges_are_ordered(plan):
    return all(left.end <= right.start for left, right in zip(plan.rows, plan.rows[1:]))


def plan_can_publish(plan):
    return ensure_publishable(plan) is plan
