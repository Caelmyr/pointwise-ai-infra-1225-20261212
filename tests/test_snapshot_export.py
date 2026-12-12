import unittest
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import scan_chunks
from csvflow.csv_schema import parse_records
from csvflow.import_policy import plan_complete_import
from csvflow.import_store import CsvImportStore
from csvflow.snapshot_export import open_lease,read_lease,lease_row_ids
def setup(s):
    rec,_,st=scan_chunks(sample_stream(False),2);p=parse_records(rec);s.publish("x",plan_complete_import((1,),p.rows,(),b"",st.position))
class TestExport(unittest.TestCase):
    def test_lease_reads_rows(self):
        with CsvImportStore() as s:
            setup(s);l=open_lease(s,"x");self.assertEqual(lease_row_ids(s,l.lease_id),("R1","R2","R3"))
    def test_old_lease_not_latest(self):
        with CsvImportStore() as s:
            setup(s);l=open_lease(s,"x");self.assertEqual(read_lease(s,l.lease_id).generation,1)
    def test_missing_lease_rejected(self):
        with CsvImportStore() as s:
            with self.assertRaises(Exception):read_lease(s,"x")
    def test_complete_view(self):
        with CsvImportStore() as s:
            setup(s);self.assertTrue(open_lease(s,"x").complete)
    def test_gaps_empty(self):
        with CsvImportStore() as s:
            setup(s);self.assertFalse(open_lease(s,"x").gaps)

