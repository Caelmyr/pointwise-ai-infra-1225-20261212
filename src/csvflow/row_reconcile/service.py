"""Apply idempotent row revisions."""
from csvflow.csv_schema import DataRow
from csvflow.record_scanner import StreamFault

from .contracts import RowState, RowStats


def reconcile_rows(incoming, existing=()) -> RowState:
    known = {row.identity: row for row in existing}
    inserted = []
    replayed = []
    conflicts = []
    for row in sorted(incoming, key=lambda item: (item.start, item.end)):
        prior = known.get(row.identity)
        if prior is None:
            known[row.identity] = row
            inserted.append(row)
        elif prior.payload()["content_digest"] == row.payload()["content_digest"]:
            replayed.append(row)
        else:
            conflicts.append(StreamFault(
                row.start,
                row.end,
                f"conflicting-row:{row.row_id}:{row.revision}",
            ))
    return RowState(
        tuple(inserted),
        tuple(replayed),
        tuple(conflicts),
        current_rows(known.values()),
    )


def current_rows(rows) -> tuple[DataRow, ...]:
    latest = {}
    for row in rows:
        prior = latest.get(row.row_id)
        if prior is None or row.revision > prior.revision:
            latest[row.row_id] = row
    return tuple(sorted(latest.values(), key=lambda item: item.row_id))


def row_histories(rows) -> dict[str, tuple[DataRow, ...]]:
    grouped = {}
    for row in rows:
        grouped.setdefault(row.row_id, []).append(row)
    return {
        key: tuple(sorted(items, key=lambda item: item.revision))
        for key, items in sorted(grouped.items())
    }


def row_ids(rows) -> tuple[str, ...]:
    return tuple(row.row_id for row in current_rows(rows))


def row_index(rows) -> dict[str, DataRow]:
    return {row.row_id: row for row in current_rows(rows)}


def revision_count(rows) -> int:
    return sum(1 for _ in rows)


def row_stats(state):
    return RowStats(len(state.inserted), len(state.replayed), len(state.conflicts), len(state.current))


def conflict_row_ids(state):
    values=[]
    for fault in state.conflicts:
        values.append(fault.reason.split(":",1)[-1])
    return tuple(values)


def has_conflicts(state):
    return bool(state.conflicts)


def current_count(state):
    return len(state.current)


def inserted_ids(state):
    return tuple(row.row_id for row in state.inserted)


def current_index(state):
    return {row.row_id:row for row in state.current}


def latest_revision(state,row_id):
    row=current_index(state).get(row_id)
    return None if row is None else row.revision


def row_summary(state):
    return {"inserted":len(state.inserted),"replayed":len(state.replayed),"conflicts":len(state.conflicts),"current":len(state.current)}


def row_map(rows):
    return {row.row_id:row for row in rows}


def revision_ids(rows):
    return tuple((row.row_id,row.revision) for row in sorted(rows,key=lambda item:(item.row_id,item.revision)))


def matching_rows(rows,row_id):
    return tuple(row for row in rows if row.row_id==row_id)


def current_signature(state):
    return tuple((row.row_id,row.revision,str(row.amount)) for row in state.current)
