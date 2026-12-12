"""P9-A chunk invariance, fault localization and malformed quote recovery."""
import random
import unittest

from csvflow.csv_schema import parse_records, recover_pending
from csvflow.fixtures import HEADER, ROW3, sample_stream
from csvflow.record_scanner import MultilineCsvScanner, scan_chunks
from csvflow.workbench import Workbench


CLEAN = sample_stream(False)
BAD = sample_stream(True)


def row_signature(rows):
    return sorted(
        (r.row_id, r.revision, str(r.amount), r.note, r.start, r.end) for r in rows
    )


def parse_width(data, width):
    scanner = MultilineCsvScanner()
    records = []
    for cursor in range(0, len(data), width):
        part, _ = scanner.feed(data[cursor:cursor + width])
        records.extend(part)
    return row_signature(parse_records(records).rows)


def parse_random(data, seed):
    rng = random.Random(seed)
    scanner = MultilineCsvScanner()
    records = []
    cursor = 0
    while cursor < len(data):
        width = rng.randint(1, 9)
        part, _ = scanner.feed(data[cursor:cursor + width])
        records.extend(part)
        cursor += width
    return row_signature(parse_records(records).rows)


class TestChunkInvariance(unittest.TestCase):
    def test_whole_one_five_and_random_cuts_agree(self):
        baseline = parse_width(CLEAN, len(CLEAN))
        self.assertEqual(parse_width(CLEAN, 1), baseline)
        self.assertEqual(parse_width(CLEAN, 5), baseline)
        for seed in range(40):
            self.assertEqual(parse_random(CLEAN, seed), baseline)

    def test_chinese_character_boundary_cut(self):
        cut = CLEAN.index("第一行".encode()) + 1
        first = MultilineCsvScanner()
        initial, _ = first.feed(CLEAN[:cut])
        second = MultilineCsvScanner.restore(first.snapshot())
        rest, _ = second.feed(CLEAN[cut:])
        parsed = parse_records((*initial, *rest))
        self.assertEqual(row_signature(parsed.rows), parse_width(CLEAN, len(CLEAN)))

    def test_paired_quotes_and_inner_newline_survive(self):
        records, _, _ = scan_chunks(CLEAN, 1)
        parsed = parse_records(records)
        r3 = next(row for row in parsed.rows if row.row_id == "R3")
        self.assertEqual(r3.note, '第一行\n第二行 "引号"')
        self.assertIn('"', r3.note)

    def test_crlf_and_lf_ranges_are_absolute_half_open(self):
        records, _, _ = scan_chunks(CLEAN, 1)
        self.assertEqual(records[0].start, 0)
        for earlier, later in zip(records, records[1:]):
            self.assertEqual(earlier.end, later.start)
        self.assertEqual(records[-1].end, 138)

    def test_process_restart_at_every_offset(self):
        baseline = parse_width(CLEAN, len(CLEAN))
        for cut in range(0, len(CLEAN), 7):
            first = MultilineCsvScanner()
            initial, _ = first.feed(CLEAN[:cut])
            second = MultilineCsvScanner.restore(first.snapshot())
            rest, _ = second.feed(CLEAN[cut:])
            parsed = parse_records((*initial, *rest))
            self.assertEqual(row_signature(parsed.rows), baseline)


class TestFaultLocalization(unittest.TestCase):
    def setUp(self):
        self.header = HEADER
        self.cases = {
            "invalid-utf8": self.header + b'R1,1,A100,1,\xff\r\nR2,1,A200,2,ok\r\n',
            "bad-amount": self.header + b'R1,1,A100,nope,x\r\nR2,1,A200,2,ok\r\n',
            "field-count": self.header + b'R1,1,A100,1\r\nR2,1,A200,2,ok\r\n',
            "bad-quote": self.header + b'R1,1,A100,1,ab"cd\r\nR2,1,A200,2,ok\r\n',
            "lone-inner-quote": self.header + b'R1,1,A100,1,"a"b"\r\nR2,1,A200,2,ok\r\n',
            "unclosed-quote": self.header + b'R1,1,A100,1,"abc\r\nR2,1,A200,2,ok\r\n',
        }

    def test_each_fault_has_absolute_range_and_reason(self):
        expected_reason = {
            "invalid-utf8": "invalid-utf8",
            "bad-amount": "invalid-row",
            "field-count": "field-count",
            "bad-quote": "invalid-csv",
            "lone-inner-quote": "invalid-csv",
            "unclosed-quote": "invalid-csv",
        }
        for name, data in self.cases.items():
            with self.subTest(name=name):
                with Workbench() as w:
                    w.start("x", strategy="A")
                    result = w.feed("x", data, 2)
                    self.assertTrue(result["faults"], name)
                    fault = result["faults"][0]
                    self.assertEqual(fault["reason"], expected_reason[name])
                    self.assertLess(fault["start"], fault["end"])
                    status = w.status("x")
                    self.assertEqual(
                        [r["row_id"] for r in status["rows"]], ["R2"],
                        f"{name} swallowed the following valid row",
                    )

    def test_bad_amount_matches_spec_range(self):
        with Workbench() as w:
            w.start("x", strategy="A")
            result = w.feed("x", BAD, 5)
            self.assertEqual(
                [(f["start"], f["end"], f["reason"]) for f in result["faults"]],
                [(63, 88, "invalid-row")],
            )

    def test_tail_half_record_stays_pending(self):
        data = self.header + b'R1,1,A100,1,ok\r\nR2,1,A200,1,'
        records, faults, state = scan_chunks(data, 3)
        self.assertTrue(state.pending)
        self.assertEqual(faults[0].reason, "unfinished-record")
        recovered_records, recovered_faults, tail, _ = recover_pending(
            state.pending, state.position
        )
        self.assertEqual(recovered_records, ())
        self.assertTrue(any(f.reason == "unfinished-record" for f in recovered_faults))
        self.assertEqual(tail, state.pending)

    def test_tail_half_record_completes_on_continuation(self):
        data = self.header + b'R1,1,A100,1,ok\r\nR2,1,A200,1,'
        with Workbench() as w:
            w.start("x", strategy="A")
            w.feed("x", data, 4)
            w.feed("x", b'note\r\n', 2)
            status = w.status("x")
            self.assertEqual(
                sorted(r["row_id"] for r in status["rows"]), ["R1", "R2"]
            )
            self.assertEqual(status["stream"]["pending_hex"], "")

    def test_bad_rows_do_not_swallow_later_rows_in_both_strategies(self):
        for strategy in ("A", "B"):
            with self.subTest(strategy=strategy):
                with Workbench() as w:
                    w.start("x", strategy=strategy)
                    w.feed("x", self.cases["bad-amount"], 1)
                    status = w.status("x")
                    self.assertIn("R2", [r["row_id"] for r in status["rows"]])


if __name__ == "__main__":
    unittest.main()
