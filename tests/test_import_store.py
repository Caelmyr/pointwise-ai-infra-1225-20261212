import unittest
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import scan_chunks
from csvflow.csv_schema import parse_records
from csvflow.import_policy import plan_complete_import
from csvflow.import_store import CsvImportStore
def parts():
    rec,_,st=scan_chunks(sample_stream(False),3);p=parse_records(rec);return rec,p.rows,st
class TestStore(unittest.TestCase):
    def test_checkpoint_roundtrip(self):
        rec,rows,st=parts()
        with CsvImportStore() as s:
            s.checkpoint("x",st.pending,st.position,st.quoted,st.quote_pending,rec,(),rows)
            self.assertEqual(len(s.rows("x")),3)
    def test_faults_roundtrip(self):
        rec,rows,st=parts();bad,_,b1=scan_chunks(sample_stream(True),3);p=parse_records(bad)
        with CsvImportStore() as s:
            s.checkpoint("x",b1.pending,b1.position,b1.quoted,b1.quote_pending,bad,p.faults,rows)
            self.assertEqual(len(s.faults("x")),1)
    def test_publish_roundtrip(self):
        rec,rows,st=parts();plan=plan_complete_import((1,),rows,(),b"",st.position)
        with CsvImportStore() as s:
            snap=s.publish("x",plan);self.assertEqual(len(s.snapshot(snap.generation).rows),3)
    def test_snapshot_idempotent(self):
        rec,rows,st=parts();plan=plan_complete_import((1,),rows,(),b"",st.position)
        with CsvImportStore() as s:
            self.assertEqual(s.publish("x",plan).generation,s.publish("x",plan).generation)
    def test_lease_stable(self):
        rec,rows,st=parts();plan=plan_complete_import((1,),rows,(),b"",st.position)
        with CsvImportStore() as s:
            snap=s.publish("x",plan);lease=s.create_lease("x");self.assertEqual(s.lease(lease.lease_id).generation,snap.generation)
    def test_unknown_snapshot(self):
        with CsvImportStore() as s:
            with self.assertRaises(Exception):s.snapshot(99)

