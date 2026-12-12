import unittest
from csvflow.record_scanner import StreamFault
from csvflow.resume_planner import ResumeRange,coverage,merge_ranges,suffix_repair,targeted_repair
class TestResume(unittest.TestCase):
    def test_targeted_exact(self):self.assertEqual(targeted_repair([StreamFault(2,5,"x")])[0].length,3)
    def test_suffix_to_position(self):self.assertEqual(suffix_repair([StreamFault(2,5,"x")],9)[0].end,9)
    def test_merge_adjacent(self):self.assertEqual(len(merge_ranges([ResumeRange(0,2),ResumeRange(2,4)])),1)
    def test_invalid_range(self):
        with self.assertRaises(ValueError):ResumeRange(5,2)
    def test_coverage_gap(self):self.assertIn("missing",coverage([ResumeRange(2,4)],6))
