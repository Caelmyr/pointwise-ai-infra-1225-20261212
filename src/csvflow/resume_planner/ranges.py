"""Range arithmetic for resumable CSV imports."""
from .contracts import ResumePlan, ResumeRange


def bounds(ranges):
    values = list(ranges)
    if not values:
        return (None, None)
    return (min(item.start for item in values), max(item.end for item in values))


def gap_length(start, end, holes):
    cursor = start
    total = 0
    for hole in sorted(holes):
        if hole.start > cursor:
            total += max(0, min(hole.start, end) - cursor)
        cursor = max(cursor, hole.end)
    if cursor < end:
        total += end - cursor
    return total


def overlaps(left, right):
    return left.start < right.end and right.start < left.end


def overlap_pairs(lefts, rights):
    return tuple((a, b) for a in lefts for b in rights if overlaps(a, b))


def clamp(item, start, end):
    return ResumeRange(max(item.start, start), min(item.end, end), item.unit)


def shift(item, amount):
    return ResumeRange(item.start + amount, item.end + amount, item.unit)


def contains_range(outer, inner):
    return outer.start <= inner.start and outer.end >= inner.end


def fully_cover(position, ranges):
    merged = sorted(ranges)
    cursor = 0
    for item in merged:
        if item.start > cursor:
            return False
        cursor = max(cursor, item.end)
    return cursor >= position


def plan_bounds(plan):
    return bounds(plan.ranges)


def plan_is_empty(plan):
    return not plan.ranges
