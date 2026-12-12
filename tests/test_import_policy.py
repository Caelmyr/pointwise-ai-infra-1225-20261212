import unittest
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import scan_chunks
from csvflow.csv_schema import parse_records
from csvflow.import_policy import plan_complete_import
def plan(data):
    rec,_,st=scan_chunks(data,4);p=parse_records(rec);return plan_complete_import(p.header,p.rows,p.faults,st.pending,st.position)
class TestPolicy(unittest.TestCase):
    def test_clean_batch_active(self):self.assertTrue(plan(sample_stream(False)).active)
    def test_bad_row_withheld(self):self.assertFalse(plan(sample_stream(True)).active)
    def test_pending_withheld(self):self.assertFalse(plan_complete_import((1,),(),(),b"x",5).active)
    def test_digest_stable(self):self.assertEqual(plan(sample_stream(False)).digest,plan(sample_stream(False)).digest)
    def test_repair_suffix(self):
        p=plan(sample_stream(True));self.assertEqual(p.repair_ranges[0].start,63)

