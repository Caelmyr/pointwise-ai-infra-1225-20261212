"""Build bounded repair requests from row faults."""
from .contracts import ResumePlan, ResumeRange


def targeted_repair(faults) -> tuple[ResumeRange, ...]:
    return merge_ranges(
        ResumeRange(fault.start, fault.end, "record")
        for fault in faults
    )


def suffix_repair(faults, position: int) -> tuple[ResumeRange, ...]:
    ordered = sorted(faults, key=lambda fault: (fault.start, fault.end))
    if not ordered:
        return ()
    return (ResumeRange(ordered[0].start, max(position, ordered[-1].end), "suffix"),)


def merge_ranges(ranges) -> tuple[ResumeRange, ...]:
    result = []
    for item in sorted(ranges):
        if item.end == item.start:
            continue
        if not result or item.start > result[-1].end:
            result.append(item)
        elif item.end > result[-1].end:
            result[-1] = ResumeRange(result[-1].start, item.end, result[-1].unit)
    return tuple(result)


def coverage(ranges, position: int) -> dict[str, object]:
    merged = merge_ranges(ranges)
    missing = []
    cursor = 0
    for item in merged:
        if item.start > cursor:
            missing.append(ResumeRange(cursor, item.start))
        cursor = max(cursor, item.end)
    if cursor < position:
        missing.append(ResumeRange(cursor, position))
    return {
        "ranges": [item.payload() for item in merged],
        "missing": [item.payload() for item in missing],
    }


def targeted_plan(faults):
    return ResumePlan(targeted_repair(faults), "targeted-records")


def suffix_plan(faults, position):
    return ResumePlan(suffix_repair(faults, position), "single-suffix")


def total_bytes(ranges):
    return sum(item.length for item in merge_ranges(ranges))


def range_contains(item, value):
    return item.start <= value < item.end


def empty_plan():
    return ResumePlan((), "no-repair")


def plan_fingerprint(plan):
    return "|".join(f"{item.start}:{item.end}" for item in plan.ranges)


def intersect(left, right):
    start=max(left.start,right.start);end=min(left.end,right.end)
    return None if start>=end else ResumeRange(start,end)


def subtract(outer, holes):
    result=[];cursor=outer.start
    for hole in sorted(holes):
        overlap=intersect(outer,hole)
        if overlap is None:continue
        if overlap.start>cursor:result.append(ResumeRange(cursor,overlap.start))
        cursor=max(cursor,overlap.end)
    if cursor<outer.end:result.append(ResumeRange(cursor,outer.end))
    return tuple(result)


def range_index(ranges):
    merged=merge_ranges(ranges)
    return {"count":len(merged),"bytes":sum(item.length for item in merged),"fragmented":len(merged)>1}


def plan_ranges(plan):
    return plan.ranges


def merge_plans(plans):
    return ResumePlan(merge_ranges(item for plan in plans for item in plan.ranges),"merged")


def range_pairs(plan):
    return tuple((item.start,item.end) for item in plan.ranges)


def repair_required(plan):
    return bool(plan.ranges)


def first_range(plan):
    return plan.ranges[0] if plan.ranges else None


def repair_is_empty(plan):
    return not plan.ranges


def repair_count(plan):
    return len(plan.ranges)


def repair_bytes(plan):
    return sum(item.length for item in plan.ranges)
