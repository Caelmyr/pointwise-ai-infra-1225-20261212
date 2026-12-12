"""Audit projections for reconciled CSV rows."""
from collections import Counter


def identity_key(row):
    return row.row_id, row.revision


def unique_identities(rows):
    return tuple(sorted({identity_key(row) for row in rows}))


def duplicate_identities(rows):
    counts = Counter(identity_key(row) for row in rows)
    return tuple(key for key, count in sorted(counts.items()) if count > 1)


def row_revision_index(rows):
    result = {}
    for row in rows:
        result.setdefault(row.row_id, []).append(row.revision)
    return {key: tuple(sorted(values)) for key, values in sorted(result.items())}


def latest_rows(rows):
    result = {}
    for row in rows:
        prior = result.get(row.row_id)
        if prior is None or row.revision > prior.revision:
            result[row.row_id] = row
    return tuple(result[key] for key in sorted(result))


def revision_gaps(rows):
    values = row_revision_index(rows)
    gaps = []
    for row_id, revisions in values.items():
        expected = set(range(1, max(revisions) + 1))
        for missing in sorted(expected - set(revisions)):
            gaps.append((row_id, missing))
    return tuple(gaps)


def accounts(rows):
    return tuple(sorted({row.account for row in rows}))


def amount_by_account(rows):
    result = {}
    for row in rows:
        result[row.account] = result.get(row.account, 0) + row.amount
    return {key: result[key] for key in sorted(result)}


def notes_with_newline(rows):
    return tuple(row.row_id for row in rows if "\n" in row.note or "\r" in row.note)


def largest_amount(rows):
    return max(rows, key=lambda row: row.amount) if rows else None


def smallest_amount(rows):
    return min(rows, key=lambda row: row.amount) if rows else None


def span_length(row):
    return row.end - row.start


def spans(rows):
    return tuple((row.start, row.end) for row in sorted(rows, key=lambda row: row.start))


def ordered_span_check(rows):
    values = spans(rows)
    return all(left[1] <= right[0] for left, right in zip(values, values[1:]))


def duplicate_span_check(rows):
    values = [(row.start, row.end) for row in rows]
    return len(values) == len(set(values))


def row_content_keys(rows):
    return tuple(sorted(row.payload()["content_digest"] for row in rows))


def history_length_map(rows):
    return {key: len(value) for key, value in row_revision_index(rows).items()}


def max_history(rows):
    lengths = history_length_map(rows)
    return max(lengths.values(), default=0)


def audit_summary(rows):
    return {
        "rows": len(rows),
        "identities": len(unique_identities(rows)),
        "duplicates": duplicate_identities(rows),
        "accounts": accounts(rows),
        "multiline": notes_with_newline(rows),
    }


def empty_audit():
    return audit_summary(())
