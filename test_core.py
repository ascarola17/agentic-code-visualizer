import unittest
from runner import trace
from agent import rule
class Core(unittest.TestCase):
    def test_loop(self):
        t=trace("a=[1,2]\ns=0\nfor n in a:\n s+=n\nprint(s)")
        self.assertEqual(t["output"],"3\n")
        self.assertTrue(any(rule(e)=="array" for e in t["events"]))
    def test_call(self):
        t=trace("def f(x):\n return x+1\nprint(f(2))")
        self.assertTrue(any(rule(e)=="stack" for e in t["events"]))
    def test_error(self):
        self.assertIsNotNone(trace("1/0")["error"])
if __name__=="__main__": unittest.main()
