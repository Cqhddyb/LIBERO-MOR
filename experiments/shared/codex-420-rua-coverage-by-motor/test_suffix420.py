from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import suffix420 as s


class Interrupted(unittest.TestCase):
    def test_no_new_identity(self):
        q = s.classify(plans,later)
        self.assertEqual((len(q['sealed']),len(q['individual']),len(q['unissued'])),(108,3,80))
        self.assertNotIn(s.REJECTED,q['unissued'])
        for name in s.NEW:
            self.assertEqual(later[name]['actor'],plans['rest'][name]['actor'])
        self.assertEqual(s.jobs(later[s.BROKEN]),s.jobs(plans['rest'][s.BROKEN])[4:])

    def test_never_reopen_rejected_or_closed(self):
        for i in (0,2,3):
            edited = deepcopy(later)
            s.jobs(edited[s.BROKEN])[0] = s.jobs(plans['rest'][s.BROKEN])[i]
            with self.assertRaises(ValueError):
                s.classify(plans,edited)

    def test_missing_or_changed(self):
        for edit in ('pop','mutate'):
            changed = deepcopy(later)
            rows = s.jobs(changed['living-routed'])
            if edit=='pop':
                rows.pop()
            else:
                rows[0]['side'] = 1
            with self.assertRaises(ValueError):
                s.classify(plans,changed)

    def test_no_partial_new_request(self):
        with TemporaryDirectory() as tmp:
            plan = later[s.BROKEN]
            store = Path(tmp)
            s.c.fresh(plan,store)
            (store/s.jobs(plan)[-1]['key']).mkdir()
            with self.assertRaises(ValueError):
                s.c.fresh(plan,store)


if __name__=='__main__':
    cat = s.h.catalog(Path(sys.argv.pop()))
    _,plans = s.c.prepare(cat)
    later = s.partition(cat,plans['rest'])
    unittest.main()
