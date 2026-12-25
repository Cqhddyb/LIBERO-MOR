import unittest
from copy import deepcopy
import bank_audit
import vla_diag_atlas_experience_card as c


class Recount(unittest.TestCase):
    def test_denominators(self):
        x=c.build()
        self.assertEqual((x['decision_cells'],x['physical_paths'],x['new_physical_trials']),(80,8,0))
        self.assertEqual(x['exam_calls'],160)
        self.assertEqual(c.frac(0,0),'N/A')
        self.assertIn('No demonstration',c.markdown(x))
        self.assertNotIn('relative',x['panels'])

    def test_inconsistent_decisions(self):
        a=c.read('experience_exam.json')['summary']['by_arm']['none']
        with self.assertRaises(ValueError):c.panel(a,2)
        bad=deepcopy(a)
        bad['all']['false_done'] += 1
        with self.assertRaises(ValueError):c.panel(bad,0)
        bad=deepcopy(a)
        bad['swap']['plate'] += 1
        with self.assertRaises(ValueError):c.panel(bad,0)


if __name__=='__main__': unittest.main()
