import unittest
from decimal import Decimal
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import scan_chunks
from csvflow.csv_schema import parse_records
from csvflow.row_reconcile import reconcile_rows,current_rows
from csvflow.import_policy import plan_complete_import,plan_stats
from csvflow.import_store import CsvImportStore
from csvflow.snapshot_export import open_lease
from csvflow.resume_planner import ResumeRange,merge_ranges,coverage
from csvflow.import_policy.helpers import normalize_amount,plan_gap_bytes,plan_repair_bytes
class TestExtended(unittest.TestCase):
    def parsed(self):
        records,_,state=scan_chunks(sample_stream(False),7)
        return parse_records(records),state
    def test_amount_normalization(self):
        self.assertEqual(str(normalize_amount("1.2")),"1.20")
    def test_negative_amount_rejected(self):
        with self.assertRaises(ValueError):normalize_amount("-1")
    def test_multiline_rows(self):
        parsed,_=self.parsed();self.assertEqual(parsed.rows[2].note.count("\n"),1)
    def test_exact_ranges(self):
        records,_,_=scan_chunks(sample_stream(False),1);self.assertEqual(len(records),4)
    def test_record_end_is_exclusive(self):
        records,_,_=scan_chunks(sample_stream(False),2);self.assertEqual(records[0].start,0)
    def test_header_is_valid(self):
        parsed,_=self.parsed();self.assertEqual(parsed.header,("row_id","revision","account","amount","note"))
    def test_bad_amount_local(self):
        records,_,_=scan_chunks(sample_stream(True),2);parsed=parse_records(records);self.assertEqual(len(parsed.faults),1)
    def test_current_after_reconcile(self):
        parsed,_=self.parsed();state=reconcile_rows(parsed.rows);self.assertEqual(len(current_rows(state.current)),3)
    def test_plan_summary_active(self):
        parsed,state=self.parsed();plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position);self.assertEqual(plan_stats(plan).mode,"complete")
    def test_plan_repair_bytes(self):
        parsed,state=self.parsed();bad,bad_faults,bad_state=scan_chunks(sample_stream(True),3);p=parse_records(bad);plan=plan_complete_import(None,p.rows,p.faults,bad_state.pending,bad_state.position);self.assertGreater(plan_repair_bytes(plan),0)
    def test_plan_gap_bytes(self):
        parsed,state=self.parsed();bad,_,bad_state=scan_chunks(sample_stream(True),3);p=parse_records(bad);plan=plan_complete_import(None,p.rows,p.faults,bad_state.pending,bad_state.position);self.assertEqual(plan_gap_bytes(plan),25)
    def test_store_reopen(self):
        parsed,state=self.parsed();store=CsvImportStore();plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position);store.publish("x",plan);self.assertEqual(len(store.latest("x").rows),3);store.close()
    def test_lease_generation(self):
        parsed,state=self.parsed();store=CsvImportStore();plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position);store.publish("x",plan);lease=open_lease(store,"x");self.assertEqual(lease.generation,1);store.close()
    def test_lease_rows(self):
        parsed,state=self.parsed();store=CsvImportStore();plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position);store.publish("x",plan);self.assertEqual([r.row_id for r in open_lease(store,"x").rows],["R1","R2","R3"]);store.close()
    def test_range_merge(self):
        self.assertEqual(len(merge_ranges([ResumeRange(0,2),ResumeRange(2,4)])),1)
    def test_range_coverage(self):
        self.assertEqual(len(coverage([ResumeRange(1,2)],4)["missing"]),2)
    def test_bad_batch_withheld(self):
        bad,_,state=scan_chunks(sample_stream(True),4);p=parse_records(bad);plan=plan_complete_import(p.header,p.rows,p.faults,state.pending,state.position);self.assertFalse(plan.active)
    def test_good_batch_digest(self):
        parsed,state=self.parsed();a=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position);b=plan_complete_import(parsed.header,tuple(reversed(parsed.rows)),(),b"",state.position);self.assertEqual(a.digest,b.digest)
    def test_rows_are_utf8(self):
        parsed,_=self.parsed();self.assertIn("普通",parsed.rows[0].note)
    def test_store_unknown_lease(self):
        store=CsvImportStore()
        with self.assertRaises(Exception):store.lease("missing")
        store.close()
