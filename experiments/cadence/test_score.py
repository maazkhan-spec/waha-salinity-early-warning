import unittest
from copy import deepcopy
from datetime import date
from score import evaluate, plus_three, partition

def row(k, day, v=.7, ready=None):
    return dict(block_id=k,acquired_date=day,available_date=ready or day,adjusted_vigour=v,valid_fraction=.8,kind="observed",scene_id=k+day)
def block(k,outcome,event=""):
    return dict(block_id=k,longitude="53.845",outcome=outcome,event_date=event)
class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.blocks=[block("a","collapse","2023-06-15"),block("b","healthy"),block("c","collapse","2023-07-01"),block("d","unknown")]
        self.obs=[row("a","2023-01-01"),row("a","2023-03-15"),row("a","2023-04-12"),row("b","2023-03-01"),row("b","2023-04-01")]
    def report(self):return evaluate(self.blocks,self.obs)
    def test_paired(self):
        s=self.report();self.assertEqual(s["monthly"]["early_at_least_3_calendar_months"]["rate"],.5)
        self.assertEqual(s["quarterly"]["early_at_least_3_calendar_months"]["rate"],0)
        self.assertEqual(s["paired_healthy_alerts"]["monthly_only"],1)
        self.assertEqual(s["monthly"]["blocks_with_no_usable_period"],2)
        self.assertEqual(s["monthly"]["usable_periods"]["numerator"],5)
    def test_same_availability_day_is_atomic(self):
        self.obs=[row("b","2023-01-02"),row("b","2023-02-01",ready="2023-04-01"),
                  row("b","2023-03-01",v=.9,ready="2023-04-01")]
        self.assertEqual(self.report()["monthly"]["healthy_ever_alerted"]["numerator"],0)
    def test_late_publication(self):
        self.obs[1]["available_date"]="2023-03-16";self.assertEqual(self.report()["paired_early"]["monthly_only"],0)
    def test_partial_and_interpolated(self):
        self.obs[1]["valid_fraction"]=.59;self.assertEqual(self.report()["paired_early"]["monthly_only"],0)
        self.obs[1]["kind"]="interpolated"
        with self.assertRaises(ValueError):self.report()
    def test_duplicate_reprocessing(self):
        self.obs.append(deepcopy(self.obs[0]))
        with self.assertRaises(ValueError):self.report()
    def test_invalid_availability(self):
        self.obs[0]["available_date"]="2022-12-30"
        with self.assertRaises(ValueError):self.report()
    def test_month_calendar(self):
        self.assertEqual(plus_three(date(2023,11,30)),date(2024,2,29))
    def test_geographic_buffer(self):
        self.assertFalse(partition("53.9"));self.assertTrue(partition("53.85"))
        self.assertFalse(partition("53.998"));self.assertFalse(partition("53.805"))
    def test_unknown_never_healthy(self):
        s=evaluate([block("z","unknown")],[])
        self.assertIsNone(s["monthly"]["healthy_ever_alerted"]["rate"])
if __name__=="__main__":unittest.main()
