"""Resolve CSV readers against their lease generation."""
from csvflow.import_store import CsvImportStore

from .contracts import ExportStats, ExportView


def open_lease(store, session_id):
    return read_lease(store, store.create_lease(session_id).lease_id)


def read_lease(store: CsvImportStore, lease_id: str) -> ExportView:
    lease = store.lease(lease_id)
    snapshot = store.snapshot(lease.generation)
    return ExportView(
        lease.lease_id,
        lease.session_id,
        lease.generation,
        snapshot.complete,
        snapshot.gaps,
        snapshot.rows,
    )


def lease_row_ids(store, lease_id):
    return tuple(row.row_id for row in read_lease(store, lease_id).rows)


def lease_is_complete(store, lease_id):
    return read_lease(store, lease_id).complete


def lease_gaps(store, lease_id):
    return read_lease(store, lease_id).gaps


def export_stats(store, lease_id):
    view=read_lease(store,lease_id)
    return ExportStats(view.generation,view.complete,len(view.rows),len(view.gaps))


def find_row(store,lease_id,row_id):
    return next((row for row in read_lease(store,lease_id).rows if row.row_id==row_id),None)


def require_complete_lease(store,lease_id):
    view=read_lease(store,lease_id)
    if not view.complete or view.gaps:
        raise ValueError("lease is incomplete")
    return view


def lease_row_payloads(store,lease_id):
    return tuple(row.payload() for row in read_lease(store,lease_id).rows)


def lease_generation(store,lease_id):
    return read_lease(store,lease_id).generation


def compare_leases(store,left,right):
    a=read_lease(store,left);b=read_lease(store,right)
    return {"same_generation":a.generation==b.generation,"left":[r.row_id for r in a.rows],"right":[r.row_id for r in b.rows]}


def row_ids(store,lease_id):
    return tuple(row.row_id for row in read_lease(store,lease_id).rows)


def lease_digest(store,lease_id):
    view=read_lease(store,lease_id)
    return f"{view.generation}:{len(view.rows)}:{view.complete}"


def lease_gap_count(store,lease_id):
    return len(read_lease(store,lease_id).gaps)


def rows_by_account(store,lease_id):
    result={}
    for row in read_lease(store,lease_id).rows:result.setdefault(row.account,[]).append(row.row_id)
    return result


def lease_contains(store,lease_id,row_id):
    return any(row.row_id==row_id for row in read_lease(store,lease_id).rows)
