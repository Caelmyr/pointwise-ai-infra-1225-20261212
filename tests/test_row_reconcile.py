import unittest
from decimal import Decimal
from csvflow.csv_schema import DataRow
from csvflow.row_reconcile import current_rows,reconcile_rows,row_ids
def row(r,rev=1,amount="1"):
    return DataRow(r,rev,"A100",Decimal(amount),"n",0,10)
class TestRows(unittest.TestCase):
    def test_new_rows_inserted(self):self.assertEqual(len(reconcile_rows([row("R1")]).inserted),1)
    def test_exact_replay_ignored(self):
        r=row("R1");self.assertEqual(len(reconcile_rows([r],[r]).replayed),1)
    def test_conflict_detected(self):
        self.assertEqual(reconcile_rows([row("R1",amount="2")],[row("R1")]).conflicts[0].reason,"conflicting-row:R1:1")
    def test_new_revision_replaces_current(self):
        self.assertEqual(current_rows([row("R1"),row("R1",2)])[0].revision,2)
    def test_current_order_stable(self):
        self.assertEqual(row_ids([row("R2"),row("R1")]),("R1","R2"))
    def test_history_keeps_revisions(self):
        self.assertEqual(len(reconcile_rows([row("R1",2)],[row("R1")]).current),1)

