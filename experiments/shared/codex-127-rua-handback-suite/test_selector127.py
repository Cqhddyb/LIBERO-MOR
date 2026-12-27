import tempfile
from pathlib import Path
import unittest

import audit127 as audit
from audit127 import api


class Selector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = api.Roster()
        cls.first = [dict(question=k,answer='A') for k in cls.roster.entries]

    def test_exclusion(self):
        self.assertEqual(len(self.first),136)
        self.assertEqual(sorted(self.roster.entries),list(self.roster.entries))
        preview = {j['request'] for j in self.roster.visual['jobs'] if j['kind']=='preview'}
        self.assertEqual(len(preview),8)
        self.assertFalse(preview.intersection(self.roster.entries))
        with self.assertRaises(ValueError):
            api.normalize(self.roster,self.first+[dict(question=next(iter(preview)),answer='A')])

    def test_crossed_controls(self):
        cards = audit.control_cross(self.roster)
        for name,result in cards.items():
            for k,d in (('four',12),('eight',6)):
                r = result[k]
                self.assertEqual(r['invalid_groups'],0)
                self.assertEqual(r['pass_rate']['d'],d)
                self.assertEqual(r['pass_rate']['n'],d if name=='verified_ceiling' else 0)

    def test_reordering_and_fixed_action(self):
        a = api.evaluate(self.roster,self.first)
        self.assertEqual(a,api.evaluate(self.roster,self.first[::-1]))
        self.assertEqual(a['history']['both_histories']['n'],12)
        self.assertEqual(a['visible_cross']['four']['pass_rate']['n'],0)
        self.assertEqual(a['vision']['visual']['actions'],{'open':12,'keep':12,'INVALID':0})
        self.assertNotIn('privileged_preview',a['vision'])

    def test_invalid_is_not_missing(self):
        for bad in (self.first[:-1],self.first+[self.first[-1]],self.first+[dict(question='x',answer='A')],
                    self.first[1:]+[{**self.first[0],'extra':False}]):
            with self.assertRaises(ValueError):
                api.normalize(self.roster,bad)
        answers = [{**r,'answer':'nothing'} for r in self.first]
        card = api.evaluate(self.roster,answers)
        self.assertEqual(card['invalid'],136)
        self.assertEqual(card['visible_cross']['four']['invalid_groups'],12)
        self.assertEqual(card['visible_cross']['eight']['invalid_groups'],6)
        self.assertIsNone(card['vision']['visual']['valid_only']['rate'])

    def test_never_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'prior'
            path.write_bytes(b'unchanged')
            with self.assertRaises(ValueError):
                self.roster.export(Path(tmp),path)
            self.assertEqual(path.read_bytes(),b'unchanged')

    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'invalid.jsonl'
            path.write_text('{"question":"key","answer":"A","answer":"B"}\n')
            with self.assertRaises(ValueError):
                api.explicit.read_submission(path)


if __name__=='__main__':
    unittest.main()
