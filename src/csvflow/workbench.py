"""Application service joining scanner, schema, snapshots, and leases."""
from csvflow.csv_schema import parse_data_records, parse_record, validate_header
from csvflow.import_policy import plan_complete_import
from csvflow.import_store import CsvImportStore
from csvflow.record_scanner import MultilineCsvScanner, ScanSnapshot, StreamFault
from csvflow.row_reconcile import reconcile_rows
from csvflow.snapshot_export import open_lease, read_lease


class Workbench:
    def __init__(self, database=":memory:"):
        self.store = CsvImportStore(database)

    def close(self): self.store.close()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    def start(self, session_id):
        state = self.store.state(session_id)
        if state is None:
            state = self.store.checkpoint(session_id, b"", 0, False, False, (), (), ())
        return state.payload()

    def feed(self, session_id, data, width=None):
        if self.store.state(session_id) is None: self.start(session_id)
        state = self.store.state(session_id)
        scanner = MultilineCsvScanner.restore(ScanSnapshot(
            state.pending, state.position, state.quoted, state.quote_pending
        ))
        records=[]; faults=[]
        step=len(data) if width is None else width
        for cursor in range(0,len(data),step):
            part, fault = scanner.feed(data[cursor:cursor+step])
            records.extend(part); faults.extend(fault)
        header_records=[]
        if not self.store.record_at(session_id, 0):
            first = next((rec for rec in records if rec.start == 0), None)
            if first is not None:
                values, error = parse_record(first)
                if error is not None:
                    faults.append(error)
                else:
                    try: validate_header(values)
                    except ValueError:
                        faults.append(StreamFault(first.start, first.end, "header-mismatch"))
                records.remove(first)
        parsed = parse_data_records(records)
        faults.extend(parsed.faults)
        reconciled = reconcile_rows(parsed.rows, self.store.rows(session_id))
        faults.extend(reconciled.conflicts)
        snap=scanner.snapshot()
        stored=self.store.checkpoint(
            session_id,snap.pending,snap.position,snap.quoted,snap.quote_pending,
            records, _dedupe(faults), reconciled.inserted,
        )
        return {
            "stream": stored.payload(),
            "records": [rec.payload() for rec in records],
            "inserted": [row.payload() for row in reconciled.inserted],
            "replayed": len(reconciled.replayed),
            "faults": [fault.payload() for fault in _dedupe(self.store.faults(session_id))],
        }

    def publish(self, session_id):
        state=self.store.state(session_id)
        rows=reconcile_rows(self.store.rows(session_id)).current
        previous=self.store.latest(session_id)
        plan=plan_complete_import(
            True if state else None, rows, self.store.faults(session_id),
            state.pending, state.position, "" if previous is None else previous.digest
        )
        snap=self.store.publish(session_id,plan) if plan.active else None
        return {"plan":plan.payload(),"snapshot":None if snap is None else snap.payload(True)}

    def lease(self, session_id): return open_lease(self.store,session_id).payload()
    def read_lease(self, lease_id): return read_lease(self.store,lease_id).payload()
    def status(self, session_id):
        state=self.store.state(session_id)
        return {"stream":state.payload(),"faults":[f.payload() for f in self.store.faults(session_id)],"rows":[r.payload() for r in self.store.rows(session_id)]}


def _dedupe(faults):
    values={(f.start,f.end,f.reason):f for f in faults}
    return tuple(values[key] for key in sorted(values))


def demo_payload(workbench):
    from csvflow.fixtures import sample_stream
    clean=sample_stream(False); bad=sample_stream(True)
    workbench.start("clean")
    feed=workbench.feed("clean",clean,1)
    published=workbench.publish("clean")
    lease=workbench.lease("clean")
    workbench.start("bad")
    broken=workbench.feed("bad",bad,3)
    held=workbench.publish("bad")
    return {
        "clean":{"rows":len(feed["inserted"]),"published":published["snapshot"] is not None,"lease_rows":[r["row_id"] for r in lease["rows"]]},
        "bad":{"faults":broken["faults"],"withheld":held["snapshot"] is None,"repair":held["plan"]["repair_ranges"]},
    }
