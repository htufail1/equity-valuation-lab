import unittest
import math
from valuation import dcf,blend,positive
class ValuationTests(unittest.TestCase):
    def test_constant_perpetuity(self):
        self.assertAlmostEqual(dcf(5,.1,0,0),50)
    def test_invalid_inputs(self):
        for args in [(5,.03,.1,.03),(5,.1,-1,.02),(None,.1,.1,.02),(float("nan"),.1,.1,.02)]:
            self.assertIsNone(dcf(*args))
    def test_monotonicity(self):
        self.assertGreater(dcf(5,.1,.2,.03),dcf(5,.1,.1,.03))
        self.assertLess(dcf(5,.2,.1,.03),dcf(5,.1,.1,.03))
    def test_blend(self):
        rows=[dict(Value=100,Raw=1,Reliability=.7),dict(Value=100,Raw=2,Reliability=.8),dict(Value=None,Raw=0,Reliability=.5)]
        fair,confidence,eligible=blend(rows)
        self.assertAlmostEqual(fair,100)
        self.assertAlmostEqual(sum(x["Weight"] for x in rows),1)
        self.assertEqual(rows[-1]["Weight"],0)
        self.assertTrue(0<=confidence<=100)
    def test_empty(self):
        self.assertIsNone(blend([]))
        self.assertFalse(positive(float("inf")))
        self.assertFalse(positive(True))
if __name__=="__main__":unittest.main()
