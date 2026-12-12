"""Baseline all-or-nothing CSV import."""
from hashlib import sha256

from csvflow.resume_planner import suffix_repair

from .contracts import ImportPlan, ImportStats


def snapshot_digest(rows) -> str:
    material = "\n".join(
        f"{row.row_id}:{row.revision}:{row.payload()['content_digest']}"
        for row in sorted(rows, key=lambda item: (item.row_id, item.revision))
    )
    return sha256(material.encode()).hexdigest()


def plan_complete_import(header, rows, faults, pending, position, previous=""):
    clean = bool(header) and not faults and not pending
    if clean:
        return ImportPlan("complete", True, True, tuple(rows), (), (), snapshot_digest(rows))
    return ImportPlan(
        "withheld",
        False,
        False,
        (),
        tuple(faults),
        suffix_repair(faults, position),
        previous,
    )


def plan_is_complete(plan):
    return plan.active and plan.complete and not plan.gaps and not plan.repair_ranges


def plan_stats(plan):
    return ImportStats(plan.mode, len(plan.rows), len(plan.gaps), sum(item.length for item in plan.repair_ranges))


def plan_row_ids(plan):
    return tuple(row.row_id for row in plan.rows)


def require_complete(plan):
    if not plan_is_complete(plan):
        raise ValueError("import plan is not complete")
    return plan


def changed_from(plan, previous):
    return plan.digest != previous


def repair_start(plan):
    return plan.repair_ranges[0].start if plan.repair_ranges else None


def repair_end(plan):
    return plan.repair_ranges[-1].end if plan.repair_ranges else None


def gap_ranges(plan):
    return tuple((gap.start, gap.end) for gap in plan.gaps)


def row_count(plan):
    return len(plan.rows)


def coverage_label(plan):
    if not plan.active:
        return "withheld"
    return "complete" if plan_is_complete(plan) else "partial"


def require_repair(plan):
    if not plan.repair_ranges:
        raise ValueError("plan has no repair range")
    return plan


def same_content(left, right):
    return left.digest == right.digest and left.complete == right.complete


def active_rows(plan):
    return plan.rows if plan.active else ()


def active_row_ids(plan):
    return tuple(row.row_id for row in active_rows(plan))


def status_record(plan):
    return {"coverage":coverage_label(plan),"rows":row_count(plan),"repair":len(plan.repair_ranges),"complete":plan_is_complete(plan)}


def can_replace(plan, current_digest):
    return plan.active and plan.digest != current_digest


def missing_row_ids(plan, expected):
    present={row.row_id for row in plan.rows}
    return tuple(row_id for row_id in expected if row_id not in present)


def plan_payload(plan):
    return {"digest":plan.digest,"mode":plan.mode,"rows":active_row_ids(plan),"gaps":gap_ranges(plan)}
