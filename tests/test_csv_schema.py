import unittest
from csvflow.fixtures import sample_stream
from csvflow.csv_schema import parse_records
from csvflow.record_scanner import scan_chunks
class TestSchema(unittest.TestCase):
    def parse(self,data):
        records,_,_=scan_chunks(data,3);return parse_records(records)
    def test_valid_rows_and_multiline_note(self):
        r=self.parse(sample_stream(False));self.assertEqual(len(r.rows),3);self.assertIn("\n",r.rows[2].note)
    def test_bad_amount_is_local_fault(self):
        r=self.parse(sample_stream(True));self.assertEqual(len(r.rows),2);self.assertEqual(r.faults[0].reason,"invalid-row")
    def test_header_mismatch(self):
        r=self.parse(b"x,y\r\nR1,1,A100,1,a\r\n");self.assertEqual(r.faults[0].reason,"header-mismatch")
    def test_invalid_utf8(self):
        r=self.parse(b"row_id,revision,account,amount,note\r\nR1,1,A100,1,\xff\r\n");self.assertEqual(r.faults[0].reason,"invalid-utf8")
    def test_field_count(self):
        r=self.parse(b"row_id,revision,account,amount,note\r\nR1,1,A100\r\n");self.assertEqual(r.faults[0].reason,"field-count")
    def test_bad_account(self):
        r=self.parse(b"row_id,revision,account,amount,note\r\nR1,1,X100,1,a\r\n");self.assertFalse(r.rows)
    def test_decimal_amount(self):
        r=self.parse(sample_stream(False));self.assertEqual(str(r.rows[0].amount),"10.50")

