"""P9-A / P9-B bad-row strategies, absolute-range repair and lease semantics."""
import base64
import os
import tempfile
import unittest

from csvflow.fixtures import ROW2_BAD, sample_stream
from csvflow.http_api import handle_api
from csvflow.workbench import Workbench


def b64(data):
    return base64.b64encode(data).decode()


class StrategyFixture(unittest.TestCase):
    bad = sample_stream(True)
    good_r2 = ROW2_BAD.replace(b"nope", b"2.00")
    suffix = ROW2_BAD.replace(b"nope", b"2.00") + sample_stream(True)[88:]

    def feed_bad(self, wb, session_id, strategy, width=5):
        wb.start(session_id, strategy=strategy)
        wb.feed(session_id, self.bad, width)
        return wb.publish(session_id)


class TestStrategyA(StrategyFixture):
    def test_partial_snapshot_adopts_valid_rows(self):
        with Workbench() as w:
            published = self.feed_bad(w, "A", "A")
            plan = published["plan"]
            self.assertEqual(plan["mode"], "partial")
            self.assertTrue(plan["active"])
            self.assertFalse(plan["complete"])
            self.assertEqual([r["row_id"] for r in plan["rows"]], ["R1", "R3"])
            self.assertEqual([(g["start"], g["end"]) for g in plan["gaps"]], [(63, 88)])
            self.assertEqual([(r["start"], r["end"]) for r in plan["repair_ranges"]], [(63, 88)])

    def test_lease_sees_partial_rows_and_gap(self):
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            view = w.lease("A")
            self.assertEqual([r["row_id"] for r in view["rows"]], ["R1", "R3"])
            self.assertFalse(view["complete"])
            self.assertEqual([(g["start"], g["end"]) for g in view["gaps"]], [(63, 88)])

    def test_repair_targets_only_bad_record_range(self):
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            status = w.repair("A", 63, 88, b64(self.good_r2))
            self.assertEqual(sorted(r["row_id"] for r in status["rows"]), ["R1", "R2", "R3"])
            self.assertEqual(status["faults"], [])
            final = w.publish("A")
            self.assertTrue(final["snapshot"]["complete"])
            self.assertEqual(
                [r["row_id"] for r in final["snapshot"]["rows"]], ["R1", "R2", "R3"]
            )

    def test_repair_is_idempotent_on_same_bytes(self):
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            first = w.repair("A", 63, 88, b64(self.good_r2))
            second = w.repair("A", 63, 88, b64(self.good_r2))
            self.assertEqual(
                sorted(r["row_id"] for r in first["rows"]),
                sorted(r["row_id"] for r in second["rows"]),
            )

    def test_different_bytes_conflict_is_rejected(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            w.repair("A", 63, 88, b64(self.good_r2))
            with self.assertRaises(StoreError):
                w.repair("A", 63, 88, b64(ROW2_BAD))

    def test_length_mismatch_is_rejected(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            with self.assertRaises(StoreError):
                w.repair("A", 63, 87, b64(self.good_r2[:24]))

    def test_cannot_rewrite_already_good_record(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            w.repair("A", 63, 88, b64(self.good_r2))
            with self.assertRaises(StoreError):
                w.repair("A", 37, 63, b64(self.bad[37:63]))

    def test_publish_after_repair_creates_new_generation(self):
        with Workbench() as w:
            self.feed_bad(w, "A", "A")
            old = w.lease("A")
            w.repair("A", 63, 88, b64(self.good_r2))
            w.publish("A")
            new = w.lease("A")
            self.assertGreater(new["generation"], old["generation"])
            stale = w.read_lease(old["lease_id"])
            self.assertEqual(stale["generation"], old["generation"])
            self.assertEqual([r["row_id"] for r in stale["rows"]], ["R1", "R3"])


class TestStrategyB(StrategyFixture):
    def test_withholds_new_snapshot_and_requires_suffix(self):
        with Workbench() as w:
            published = self.feed_bad(w, "B", "B")
            plan = published["plan"]
            self.assertEqual(plan["mode"], "withheld")
            self.assertFalse(plan["active"])
            self.assertEqual(plan["rows"], [])
            self.assertEqual(
                [(r["start"], r["end"]) for r in plan["repair_ranges"]], [(63, 137)]
            )
            self.assertIsNone(published["snapshot"])

    def test_no_lease_when_no_snapshot_exists(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            self.feed_bad(w, "B", "B")
            with self.assertRaises(StoreError):
                w.lease("B")

    def test_previous_snapshot_remains_visible(self):
        with Workbench() as w:
            w.start("base")
            w.feed("base", sample_stream(False), 5)
            w.publish("base")
            baseline_lease = w.lease("base")
            self.feed_bad(w, "base", "B")
            held = w.publish("base")
            self.assertIsNone(held["snapshot"])
            view = w.read_lease(baseline_lease["lease_id"])
            self.assertEqual(view["generation"], baseline_lease["generation"])
            self.assertEqual([r["row_id"] for r in view["rows"]], ["R1", "R2", "R3"])

    def test_suffix_repair_repairs_to_batch_end(self):
        with Workbench() as w:
            self.feed_bad(w, "B", "B")
            status = w.repair("B", 63, 137, b64(self.suffix))
            self.assertEqual(sorted(r["row_id"] for r in status["rows"]),
                             ["R1", "R2", "R3"])
            final = w.publish("B")
            self.assertTrue(final["snapshot"]["complete"])
            self.assertEqual(
                [r["row_id"] for r in final["snapshot"]["rows"]], ["R1", "R2", "R3"]
            )

    def test_suffix_repair_conflict_and_idempotency(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            self.feed_bad(w, "B", "B")
            w.repair("B", 63, 137, b64(self.suffix))
            w.repair("B", 63, 137, b64(self.suffix))
            with self.assertRaises(StoreError):
                w.repair("B", 63, 137, b64(b"x" * 74))


class TestStrategiesChangeVisibleRows(unittest.TestCase):
    def test_choice_changes_downstream_lease_contents(self):
        visible = {}
        for strategy in ("A", "B"):
            with Workbench() as w:
                w.start("s", strategy=strategy)
                w.feed("s", sample_stream(True), 3)
                published = w.publish("s")
                if published["snapshot"] is None:
                    visible[strategy] = None
                else:
                    visible[strategy] = w.lease("s")
        self.assertEqual([r["row_id"] for r in visible["A"]["rows"]], ["R1", "R3"])
        self.assertIsNone(visible["B"])


class TestRevisionsAndLeases(StrategyFixture):
    def _repaired_session(self, wb, session_id="s"):
        wb.start(session_id, strategy="A")
        wb.feed(session_id, self.bad, 5)
        wb.publish(session_id)
        wb.repair(session_id, 63, 88, b64(self.good_r2))
        wb.publish(session_id)

    def test_new_revision_forms_new_current_view(self):
        with Workbench() as w:
            self._repaired_session(w)
            old_lease = w.lease("s")
            w.feed("s", b'R1,2,A100,11.00,"updated"\r\n', 2)
            w.publish("s")
            new_lease = w.lease("s")
            self.assertEqual(
                next(r for r in new_lease["rows"] if r["row_id"] == "R1")["revision"], 2
            )
            stale = w.read_lease(old_lease["lease_id"])
            old_r1 = next(r for r in stale["rows"] if r["row_id"] == "R1")
            self.assertEqual(old_r1["revision"], 1)
            self.assertEqual(old_r1["amount"], "10.5")

    def test_same_revision_different_content_is_conflict(self):
        with Workbench() as w:
            self._repaired_session(w)
            result = w.feed("s", b'R1,1,A100,99.99,"changed"\r\n', 3)
            self.assertTrue(
                any(f["reason"] == "conflicting-row:R1:1" for f in result["faults"])
            )

    def test_identity_is_row_id_and_revision(self):
        with Workbench() as w:
            self._repaired_session(w)
            rows = w.store.rows("s")
            identities = sorted((r.row_id, r.revision) for r in rows)
            self.assertIn(("R1", 1), identities)
            self.assertIn(("R2", 1), identities)
            self.assertIn(("R3", 1), identities)


class TestRepairPersistence(unittest.TestCase):
    def test_repairs_leases_and_rows_survive_reopen(self):
        db = tempfile.mktemp(suffix=".db")
        try:
            with Workbench(db) as w:
                w.start("s", strategy="A")
                w.feed("s", sample_stream(True), 5)
                w.publish("s")
                old_lease = w.lease("s")
                w.repair("s", 63, 88, b64(ROW2_BAD.replace(b"nope", b"2.00")))
                w.publish("s")
                new_lease = w.lease("s")
            with Workbench(db) as reopened:
                stale = reopened.read_lease(old_lease["lease_id"])
                fresh = reopened.read_lease(new_lease["lease_id"])
                self.assertEqual([r["row_id"] for r in stale["rows"]], ["R1", "R3"])
                self.assertEqual(
                    sorted(r["row_id"] for r in fresh["rows"]),
                    ["R1", "R2", "R3"],
                )
                status = reopened.status("s")
                self.assertEqual(status["stream"]["strategy"], "A")
                self.assertEqual(
                    [(r["start"], r["end"]) for r in status["repairs"]], [(63, 88)]
                )
        finally:
            for suffix in ("", "-wal", "-shm"):
                path = db + suffix
                if os.path.exists(path):
                    os.remove(path)

    def test_strategy_is_fixed_for_session(self):
        with Workbench() as w:
            w.start("s", strategy="A")
            payload = w.start("s", strategy="B")
            self.assertEqual(payload["strategy"], "A")


class TestMultipleFaults(unittest.TestCase):
    def setUp(self):
        self.header = b"row_id,revision,account,amount,note\r\n"
        self.data = (
            self.header
            + b'R1,1,A100,nope,x\r\nR2,1,A200,2.00,y\r\n'
            + b'R3,1,A300,bad,z\r\nR4,1,A400,4.00,w\r\n'
        )

    def test_strategy_a_targets_each_bad_record_separately(self):
        with Workbench() as w:
            w.start("s", strategy="A")
            feed = w.feed("s", self.data, 3)
            ranges = [(f["start"], f["end"]) for f in feed["faults"]]
            self.assertEqual(ranges, [(37, 55), (73, 90)])
            plan = w.publish("s")["plan"]
            self.assertEqual(
                [r["row_id"] for r in plan["rows"]], ["R2", "R4"]
            )
            self.assertEqual(
                [r["start"] for r in plan["repair_ranges"]], [37, 73]
            )

    def test_partial_repairs_shrink_outstanding_ranges(self):
        with Workbench() as w:
            w.start("s", strategy="A")
            feed = w.feed("s", self.data, 3)
            first_range = (feed["faults"][0]["start"], feed["faults"][0]["end"])
            w.repair("s", *first_range, b64(b'R1,1,A100,1.00,x\r\n'))
            status = w.status("s")
            self.assertEqual(
                [r["row_id"] for r in status["rows"]], ["R1", "R2", "R4"]
            )
            self.assertEqual(
                [(r["start"], r["end"]) for r in status["repair_ranges"]], [(73, 90)]
            )
            second = next(f for f in status["faults"] if f["reason"] == "invalid-row")
            w.repair("s", second["start"], second["end"], b64(b'R3,1,A300,3.0,z\r\n'))
            final = w.publish("s")
            self.assertTrue(final["snapshot"]["complete"])
            self.assertEqual(
                [r["row_id"] for r in final["snapshot"]["rows"]],
                ["R1", "R2", "R3", "R4"],
            )

    def test_strategy_b_merges_into_single_suffix(self):
        with Workbench() as w:
            w.start("s", strategy="B")
            w.feed("s", self.data, 7)
            plan = w.publish("s")["plan"]
            self.assertFalse(plan["active"])
            self.assertEqual(
                [(r["start"], r["end"]) for r in plan["repair_ranges"]], [(37, 108)]
            )


class TestRepairOverHttp(StrategyFixture):
    def test_http_repair_routes_and_errors(self):
        with Workbench() as w:
            w.start("s", strategy="A")
            handle_api(w, "POST", "/v1/streams/chunk",
                       {"session_id": "s", "data_b64": b64(self.bad), "chunk_width": 4})
            handle_api(w, "POST", "/v1/streams/publish", {"session_id": "s"})
            status, body = handle_api(
                w, "POST", "/v1/streams/repair",
                {"session_id": "s", "start": 63, "end": 88, "data_b64": b64(self.good_r2)},
            )
            self.assertEqual(status, 200)
            self.assertEqual(sorted(r["row_id"] for r in body["rows"]),
                             ["R1", "R2", "R3"])
            status, body = handle_api(
                w, "POST", "/v1/streams/repair",
                {"session_id": "s", "start": 63, "end": 88, "data_b64": b64(ROW2_BAD)},
            )
            self.assertEqual(status, 400)
            self.assertEqual(body["error"], "invalid-request")
            status, body = handle_api(
                w, "POST", "/v1/streams/repair", {"session_id": "s"}
            )
            self.assertEqual(status, 400)
            self.assertEqual(body["error"], "missing-field")


class TestStrategyValidation(unittest.TestCase):
    def test_unknown_strategy_rejected(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            with self.assertRaises(StoreError):
                w.start("s", strategy="C")

    def test_unknown_session_rejected(self):
        from csvflow.import_store import StoreError
        with Workbench() as w:
            with self.assertRaises(StoreError):
                w.repair("missing", 0, 1, b64(b"x"))
            with self.assertRaises(StoreError):
                w.publish("missing")


class TestSpecNarrative(unittest.TestCase):
    """End-to-end walkthrough matching the acceptance narrative byte for byte."""

    def test_strategy_a_first_round_and_repair(self):
        with Workbench() as w:
            w.start("s", strategy="A")
            w.feed("s", sample_stream(True), 5)
            first = w.publish("s")
            self.assertEqual(
                [r["row_id"] for r in first["plan"]["rows"]], ["R1", "R3"]
            )
            self.assertEqual(
                [(g["start"], g["end"]) for g in first["plan"]["gaps"]], [(63, 88)]
            )
            self.assertEqual(
                [(r["start"], r["end"]) for r in first["plan"]["repair_ranges"]],
                [(63, 88)],
            )
            w.repair("s", 63, 88, b64(ROW2_BAD.replace(b"nope", b"2.00")))
            final = w.publish("s")
            self.assertTrue(final["snapshot"]["complete"])
            self.assertEqual(
                [r["row_id"] for r in final["snapshot"]["rows"]],
                ["R1", "R2", "R3"],
            )

    def test_strategy_b_keeps_previous_snapshot_and_uses_suffix(self):
        with Workbench() as w:
            # A prior complete snapshot in its own session establishes the
            # downstream baseline that strategy B must leave untouched.
            w.start("baseline", strategy="B")
            w.feed("baseline", sample_stream(False), 4)
            w.publish("baseline")
            baseline = w.lease("baseline")
            # A bad batch withholds its rows and requests a suffix repair.
            w.start("s", strategy="B")
            w.feed("s", sample_stream(True), 4)
            held = w.publish("s")
            self.assertIsNone(held["snapshot"])
            self.assertEqual(
                [(r["start"], r["end"]) for r in held["plan"]["repair_ranges"]],
                [(63, 137)],
            )
            unchanged = w.read_lease(baseline["lease_id"])
            self.assertEqual(unchanged["generation"], baseline["generation"])
            suffix = ROW2_BAD.replace(b"nope", b"2.00") + sample_stream(True)[88:]
            w.repair("s", 63, 137, b64(suffix))
            final = w.publish("s")
            self.assertTrue(final["snapshot"]["complete"])
            self.assertEqual(
                [r["row_id"] for r in final["snapshot"]["rows"]],
                ["R1", "R2", "R3"],
            )
            # The earlier lease is still bound to its original generation.
            self.assertEqual(
                w.read_lease(baseline["lease_id"])["generation"],
                baseline["generation"],
            )

    def test_revision_two_creates_new_view_without_touching_old_lease(self):
        with Workbench() as w:
            w.start("s", strategy="A")
            w.feed("s", sample_stream(True), 5)
            w.publish("s")
            w.repair("s", 63, 88, b64(ROW2_BAD.replace(b"nope", b"2.00")))
            w.publish("s")
            old_lease = w.lease("s")
            w.feed("s", b'R1,2,A100,11.00,"updated"\r\n', 2)
            w.publish("s")
            new_lease = w.lease("s")
            self.assertNotEqual(new_lease["generation"], old_lease["generation"])
            old_view = w.read_lease(old_lease["lease_id"])
            self.assertEqual(
                next(r for r in old_view["rows"] if r["row_id"] == "R1")["revision"], 1
            )
            self.assertEqual(
                next(r for r in new_lease["rows"] if r["row_id"] == "R1")["revision"], 2
            )


if __name__ == "__main__":
    unittest.main()
