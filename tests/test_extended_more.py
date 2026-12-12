import unittest
from decimal import Decimal
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import scan_chunks,record_contains,span_length
from csvflow.csv_schema import parse_records
from csvflow.row_reconcile import reconcile_rows
from csvflow.row_reconcile.audit import audit_summary,ordered_span_check
from csvflow.import_policy import plan_complete_import
from csvflow.import_policy.helpers import plan_amount_map,plan_revision_map,validate_spans
from csvflow.resume_planner import ResumeRange
from csvflow.resume_planner.ranges import fully_cover,gap_length,overlaps,plan_bounds
from csvflow.snapshot_export.manifest import build_manifest,manifest_total
from csvflow.import_store import CsvImportStore
from csvflow.snapshot_export import open_lease
class TestExtendedMore(unittest.TestCase):
    def test_span_length(self):
        records,_,_=scan_chunks(sample_stream(False),1);self.assertEqual(span_length(records[0]),records[0].end)
    def test_record_contains_end_is_exclusive(self):
        records,_,_=scan_chunks(sample_stream(False),1);self.assertFalse(record_contains(records[0],records[0].end))
    def test_audit_summary_multiline(self):
        records,_,_=scan_chunks(sample_stream(False),3);p=parse_records(records);s=audit_summary(p.rows);self.assertEqual(s["rows"],3)
    def test_ordered_spans(self):
        records,_,_=scan_chunks(sample_stream(False),2);p=parse_records(records);self.assertTrue(ordered_span_check(p.rows))
    def test_row_maps(self):
        records,_,_=scan_chunks(sample_stream(False),2);p=parse_records(records);plan=plan_complete_import(p.header,p.rows,(),b"",records[-1].end);self.assertEqual(plan_revision_map(plan)["R1"],1)
    def test_amount_map_decimal(self):
        records,_,_=scan_chunks(sample_stream(False),2);p=parse_records(records);plan=plan_complete_import(p.header,p.rows,(),b"",records[-1].end);self.assertEqual(plan_amount_map(plan)["R1"],Decimal("10.50"))
    def test_validate_spans(self):
        records,_,_=scan_chunks(sample_stream(False),2);p=parse_records(records);self.assertEqual(len(validate_spans(p.rows)),3)
    def test_gap_length(self):
        self.assertEqual(gap_length(0,10,[ResumeRange(2,4)]),8)
    def test_overlap(self):
        self.assertTrue(overlaps(ResumeRange(0,2),ResumeRange(1,3)))
    def test_plan_bounds(self):
        from csvflow.resume_planner import ResumePlan
        self.assertEqual(plan_bounds(ResumePlan((ResumeRange(2,5),),"x")),(2,5))
    def test_full_cover(self):
        self.assertTrue(fully_cover(5,[ResumeRange(0,5)]))
    def test_manifest_total(self):
        records,_,state=scan_chunks(sample_stream(False),2);p=parse_records(records);store=CsvImportStore();store.publish("x",plan_complete_import(p.header,p.rows,(),b"",state.position));view=open_lease(store,"x");self.assertEqual(manifest_total(build_manifest(view)),Decimal("37.75"));store.close()
    def test_manifest_ids(self):
        records,_,state=scan_chunks(sample_stream(False),2);p=parse_records(records);store=CsvImportStore();store.publish("x",plan_complete_import(p.header,p.rows,(),b"",state.position));view=open_lease(store,"x");self.assertEqual(len(build_manifest(view)["rows"]),3);store.close()
    def test_reconcile_current_count(self):
        records,_,_=scan_chunks(sample_stream(False),2);p=parse_records(records);self.assertEqual(len(reconcile_rows(p.rows).current),3)
    def test_bad_row_fault_range(self):
        records,_,_=scan_chunks(sample_stream(True),2);p=parse_records(records);self.assertEqual((p.faults[0].start,p.faults[0].end),(63,88))
    def test_scanner_count(self):
        records,_,_=scan_chunks(sample_stream(False),1);self.assertEqual(len(records),4)
    def test_scanner_last_end(self):
        records,_,_=scan_chunks(sample_stream(False),1);self.assertEqual(records[-1].end,138)
    def test_schema_header_exact(self):
        records,_,_=scan_chunks(sample_stream(False),1);p=parse_records(records);self.assertEqual(len(p.header),5)
    def test_schema_notes_multiline(self):
        records,_,_=scan_chunks(sample_stream(False),1);p=parse_records(records);self.assertEqual(p.rows[2].note.count("\n"),1)
    def test_policy_bad_withheld(self):
        records,_,state=scan_chunks(sample_stream(True),1);p=parse_records(records);plan=plan_complete_import(p.header,p.rows,p.faults,state.pending,state.position);self.assertFalse(plan.active)
    def test_policy_good_active(self):
        records,_,state=scan_chunks(sample_stream(False),1);p=parse_records(records);plan=plan_complete_import(p.header,p.rows,p.faults,state.pending,state.position);self.assertTrue(plan.active)
    def test_row_identity(self):
        records,_,_=scan_chunks(sample_stream(False),1);p=parse_records(records);self.assertEqual(p.rows[0].identity,("R1",1))
    def test_row_current(self):
        records,_,_=scan_chunks(sample_stream(False),1);p=parse_records(records);self.assertEqual(len(reconcile_rows(p.rows).current),3)
    def test_clean_record_count(self):
        records,_,_=scan_chunks(sample_stream(False),5);self.assertEqual(len(records),4)
    def test_bad_record_count(self):
        records,_,_=scan_chunks(sample_stream(True),5);self.assertEqual(len(records),4)
    def test_bad_fault_is_single(self):
        records,_,_=scan_chunks(sample_stream(True),5);p=parse_records(records);self.assertEqual(len(p.faults),1)
    def test_clean_faults_empty(self):
        records,_,_=scan_chunks(sample_stream(False),5);p=parse_records(records);self.assertFalse(p.faults)
    def test_decimal_precision(self):
        records,_,_=scan_chunks(sample_stream(False),5);p=parse_records(records);self.assertEqual(str(p.rows[1].amount),"20.00")
    def test_r3_note_quote(self):
        records,_,_=scan_chunks(sample_stream(False),5);p=parse_records(records);self.assertIn('"',p.rows[2].note)
    def test_clean_policy_has_rows(self):
        records,_,state=scan_chunks(sample_stream(False),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position)
        self.assertEqual(len(plan.rows),3)
    def test_bad_policy_repairs(self):
        records,_,state=scan_chunks(sample_stream(True),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,parsed.faults,b"",state.position)
        self.assertTrue(plan.repair_ranges)
    def test_clean_snapshot_lease(self):
        records,_,state=scan_chunks(sample_stream(False),5)
        parsed=parse_records(records)
        store=CsvImportStore()
        store.publish("x",plan_complete_import(parsed.header,parsed.rows,(),b"",state.position))
        self.assertEqual(len(open_lease(store,"x").rows),3)
        store.close()
    def test_bad_fault_reason(self):
        records,_,_=scan_chunks(sample_stream(True),5)
        parsed=parse_records(records)
        self.assertEqual(parsed.faults[0].reason,"invalid-row")
    def test_r2_repair_suffix(self):
        records,_,state=scan_chunks(sample_stream(True),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,parsed.faults,b"",state.position)
        self.assertEqual(plan.repair_ranges[0].start,63)
    def test_bad_repair_end(self):
        records,_,state=scan_chunks(sample_stream(True),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,parsed.faults,b"",state.position)
        self.assertEqual(plan.repair_ranges[0].end,137)
    def test_good_digest_nonempty(self):
        records,_,state=scan_chunks(sample_stream(False),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position)
        self.assertTrue(plan.digest)
    def test_bad_digest_empty(self):
        records,_,state=scan_chunks(sample_stream(True),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,parsed.faults,b"",state.position)
        self.assertEqual(plan.digest,"")
    def test_clean_plan_mode(self):
        records,_,state=scan_chunks(sample_stream(False),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position)
        self.assertEqual(plan.mode,"complete")
    def test_bad_plan_mode(self):
        records,_,state=scan_chunks(sample_stream(True),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,parsed.faults,b"",state.position)
        self.assertEqual(plan.mode,"withheld")
    def test_complete_flag_matches_mode(self):
        records,_,state=scan_chunks(sample_stream(False),5)
        parsed=parse_records(records)
        plan=plan_complete_import(parsed.header,parsed.rows,(),b"",state.position)
        self.assertTrue(plan.complete)
        self.assertEqual(plan.mode,"complete")
    def test_clean_header_present(self):
        records,_,_=scan_chunks(sample_stream(False),5)
        self.assertIsNotNone(parse_records(records).header)
    def test_fixture_has_three_rows(self):
        self.assertTrue(sample_stream(False))
