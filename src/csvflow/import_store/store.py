"""Transactional SQLite storage for CSV sessions and leases."""
from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time

from csvflow.csv_schema import DataRow
from csvflow.record_scanner import CsvRecord, StreamFault

from .contracts import Lease, RepairFragment, Snapshot, StoreError, StreamState


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS streams(session_id TEXT PRIMARY KEY,pending BLOB,position INTEGER,quoted INTEGER,quote_pending INTEGER,revision INTEGER,strategy TEXT NOT NULL DEFAULT 'B');
CREATE TABLE IF NOT EXISTS records(session_id TEXT,record_start INTEGER,record_end INTEGER,raw_hex TEXT,PRIMARY KEY(session_id,record_start));
CREATE TABLE IF NOT EXISTS faults(session_id TEXT,range_start INTEGER,range_end INTEGER,reason TEXT,PRIMARY KEY(session_id,range_start,range_end,reason));
CREATE TABLE IF NOT EXISTS rows(session_id TEXT,row_id TEXT,revision INTEGER,payload TEXT,PRIMARY KEY(session_id,row_id,revision));
CREATE TABLE IF NOT EXISTS snapshots(generation INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT,complete INTEGER,digest TEXT,gaps_json TEXT);
CREATE TABLE IF NOT EXISTS snapshot_rows(generation INTEGER,row_id TEXT,revision INTEGER,payload TEXT,PRIMARY KEY(generation,row_id,revision));
CREATE TABLE IF NOT EXISTS leases(lease_id TEXT PRIMARY KEY,session_id TEXT,generation INTEGER);
CREATE TABLE IF NOT EXISTS repairs(session_id TEXT,range_start INTEGER,range_end INTEGER,raw_hex TEXT,PRIMARY KEY(session_id,range_start,range_end));
"""

STRATEGIES = ("A", "B")


class CsvImportStore:
    def __init__(self, path=":memory:"):
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        self._migrate()

    def _migrate(self):
        columns = {row["name"] for row in self.connection.execute("PRAGMA table_info(streams)")}
        if "strategy" not in columns:
            self.connection.execute("ALTER TABLE streams ADD COLUMN strategy TEXT NOT NULL DEFAULT 'B'")
            self.connection.commit()

    def close(self): self.connection.close()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    @contextmanager
    def transaction(self):
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            yield self.connection
        except Exception:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def state(self, session_id):
        row = self.connection.execute("SELECT * FROM streams WHERE session_id=?", (session_id,)).fetchone()
        if row is None: return None
        return StreamState(
            row["session_id"], bytes(row["pending"]), row["position"],
            bool(row["quoted"]), bool(row["quote_pending"]), row["revision"],
            row["strategy"],
        )

    def checkpoint(self, session_id, pending, position, quoted, quote_pending, records, faults, rows, strategy="B"):
        with self.transaction() as c:
            prior = c.execute("SELECT revision,strategy FROM streams WHERE session_id=?", (session_id,)).fetchone()
            if prior is None:
                revision = 1
                if strategy not in STRATEGIES:
                    raise StoreError("strategy must be 'A' or 'B'")
                effective = strategy
            else:
                revision = prior["revision"] + 1
                effective = prior["strategy"]
            c.execute(
                "INSERT INTO streams VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET pending=excluded.pending,position=excluded.position,"
                "quoted=excluded.quoted,quote_pending=excluded.quote_pending,revision=excluded.revision,strategy=excluded.strategy",
                (session_id, pending, position, int(quoted), int(quote_pending), revision, effective),
            )
            for rec in records:
                c.execute("INSERT OR REPLACE INTO records VALUES(?,?,?,?)", (session_id, rec.start, rec.end, rec.raw.hex()))
            for fault in faults:
                c.execute("INSERT OR IGNORE INTO faults VALUES(?,?,?,?)", (session_id, fault.start, fault.end, fault.reason))
            for row in rows:
                c.execute("INSERT OR IGNORE INTO rows VALUES(?,?,?,?)", (session_id, row.row_id, row.revision, json.dumps(row.payload(), ensure_ascii=False, sort_keys=True)))
        return StreamState(session_id, pending, position, quoted, quote_pending, revision, effective)

    def faults(self, session_id):
        return tuple(StreamFault(r["range_start"], r["range_end"], r["reason"])
                     for r in self.connection.execute("SELECT * FROM faults WHERE session_id=? ORDER BY range_start", (session_id,)))

    def rows(self, session_id):
        result = []
        for r in self.connection.execute("SELECT payload FROM rows WHERE session_id=?", (session_id,)):
            p = json.loads(r["payload"])
            result.append(DataRow(p["row_id"], p["revision"], p["account"], Decimal(p["amount"]), p["note"], p["start"], p["end"]))
        return tuple(result)

    def records(self, session_id):
        result = []
        for r in self.connection.execute(
            "SELECT * FROM records WHERE session_id=? ORDER BY record_start", (session_id,)
        ):
            result.append(CsvRecord(r["record_start"], r["record_end"], bytes.fromhex(r["raw_hex"])))
        return tuple(result)

    def header_seen(self, session_id) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM records WHERE session_id=? AND record_start=0", (session_id,)
        ).fetchone()
        return row is not None

    def mark_header(self, session_id, record):
        with self.transaction() as c:
            c.execute("INSERT OR REPLACE INTO records VALUES(?,?,?,?)",
                      (session_id, record.start, record.end, record.raw.hex()))

    def record_at(self, session_id: str, start: int) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM records WHERE session_id=? AND record_start=?",
            (session_id, start),
        ).fetchone()
        return row is not None

    def repairs(self, session_id):
        result = []
        for r in self.connection.execute(
            "SELECT * FROM repairs WHERE session_id=? ORDER BY range_start", (session_id,)
        ):
            result.append(RepairFragment(r["range_start"], r["range_end"], bytes.fromhex(r["raw_hex"])))
        return tuple(result)

    def save_repair(self, session_id, start, end, data):
        with self.transaction() as c:
            c.execute("INSERT OR REPLACE INTO repairs VALUES(?,?,?,?)", (session_id, start, end, data.hex()))

    def replace_rows_faults(self, session_id, faults, rows):
        """Rebuild the derived fault/row tables after an absolute-range repair."""
        with self.transaction() as c:
            c.execute("DELETE FROM faults WHERE session_id=?", (session_id,))
            c.execute("DELETE FROM rows WHERE session_id=?", (session_id,))
            for fault in faults:
                c.execute("INSERT OR IGNORE INTO faults VALUES(?,?,?,?)", (session_id, fault.start, fault.end, fault.reason))
            for row in rows:
                c.execute("INSERT OR IGNORE INTO rows VALUES(?,?,?,?)",
                          (session_id, row.row_id, row.revision, json.dumps(row.payload(), ensure_ascii=False, sort_keys=True)))

    def publish(self, session_id, plan):
        with self.transaction() as c:
            prior = c.execute(
                "SELECT generation FROM snapshots WHERE session_id=? AND digest=? ORDER BY generation DESC LIMIT 1",
                (session_id, plan.digest),
            ).fetchone()
            if prior:
                gen = prior["generation"]
            else:
                cur = c.execute(
                    "INSERT INTO snapshots VALUES(NULL,?,?,?,?)",
                    (session_id, int(plan.complete), plan.digest,
                     json.dumps([f.payload() for f in plan.gaps], sort_keys=True)),
                )
                gen = cur.lastrowid
                for row in plan.rows:
                    c.execute("INSERT INTO snapshot_rows VALUES(?,?,?,?)",
                              (gen, row.row_id, row.revision, json.dumps(row.payload(), ensure_ascii=False, sort_keys=True)))
        return self.snapshot(gen)

    def snapshot(self, generation):
        s = self.connection.execute("SELECT * FROM snapshots WHERE generation=?", (generation,)).fetchone()
        if s is None: raise StoreError("unknown snapshot")
        rows = []
        for r in self.connection.execute("SELECT payload FROM snapshot_rows WHERE generation=? ORDER BY row_id,revision", (generation,)):
            p = json.loads(r["payload"])
            rows.append(DataRow(p["row_id"], p["revision"], p["account"], Decimal(p["amount"]), p["note"], p["start"], p["end"]))
        return Snapshot(s["generation"], s["session_id"], bool(s["complete"]), s["digest"], tuple(json.loads(s["gaps_json"])), tuple(rows))

    def latest(self, session_id):
        r = self.connection.execute("SELECT generation FROM snapshots WHERE session_id=? ORDER BY generation DESC LIMIT 1", (session_id,)).fetchone()
        return None if r is None else self.snapshot(r["generation"])

    def create_lease(self, session_id):
        snap = self.latest(session_id)
        if snap is None: raise StoreError("no snapshot")
        lid = sha256(f"{session_id}:{snap.generation}:{time.time_ns()}".encode()).hexdigest()
        with self.transaction() as c:
            c.execute("INSERT INTO leases VALUES(?,?,?)", (lid, session_id, snap.generation))
        return Lease(lid, session_id, snap.generation)

    def lease(self, lease_id):
        r = self.connection.execute("SELECT * FROM leases WHERE lease_id=?", (lease_id,)).fetchone()
        if r is None: raise StoreError("unknown lease")
        return Lease(r["lease_id"], r["session_id"], r["generation"])
