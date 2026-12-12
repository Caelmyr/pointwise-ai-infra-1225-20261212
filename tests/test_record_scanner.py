import unittest
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import MultilineCsvScanner, scan_chunks

class TestScanner(unittest.TestCase):
    def test_whole_and_bytewise_ranges_equal(self):
        data=sample_stream(False);a=scan_chunks(data,len(data))[0];b=scan_chunks(data,1)[0]
        self.assertEqual([r.payload() for r in a],[r.payload() for r in b])
    def test_multiline_field_is_one_record(self):
        records,_,_=scan_chunks(sample_stream(False),1)
        self.assertEqual(len(records),4)
    def test_restore_inside_quoted_field(self):
        data=sample_stream(False);cut=data.index("第一行".encode())+1
        s=MultilineCsvScanner();a,_=s.feed(data[:cut]);t=MultilineCsvScanner.restore(s.snapshot());b,_=t.feed(data[cut:])
        self.assertEqual(len((*a,*b)),4)
    def test_unfinished_record_is_pending(self):
        _,faults,state=scan_chunks(b'row_id,revision',3)
        self.assertTrue(state.pending);self.assertEqual(faults[0].reason,"unfinished-record")
    def test_record_limit_is_fatal(self):
        s=MultilineCsvScanner();_,faults=s.feed(b"x"*262145)
        self.assertEqual(faults[0].reason,"record-too-long");self.assertTrue(s.snapshot().fatal)
    def test_lf_in_quote_does_not_end_record(self):
        records,_,_=scan_chunks(b'id,1,A100,1,"a\nb"\r\n',1)
        self.assertEqual(records[0].end,len(records[0].raw))
    def test_crlf_is_included(self):
        records,_,_=scan_chunks(b"a,b\r\n",1)
        self.assertTrue(records[0].raw.endswith(b"\r\n"))

