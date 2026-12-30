from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exposure297 as e
from exposure297 import p, pin, read, HERE


def fake():
    return [dict(key=j['key'],end=pin([j,0]),sensor=pin([j,1]),trace=pin([j,2])) for j in p.subset('test')]


class TestVisibility(unittest.TestCase):
    def proof(self):
        return e.build('X',read(HERE/'train-views.json'),read(HERE/'fit.json'),fake())

    def test_synthetic_pairs(self):
        result = e.run(fake())
        self.assertNotEqual(result['X']['evidence'],result['Y']['evidence'])
        self.assertEqual([a['pairs'] for a in result.values()],[32,32])
        self.assertFalse(result['X']['recognition_claim_allowed'])

    def test_missing_or_disabled(self):
        for key,value in [('active',False),('pixels',{}),('policy_input',pin('x'))]:
            d = self.proof()
            d['views'][0][key] = value
            with self.assertRaises(ValueError):
                e.check('X',d,pin(d))

    def test_changed_control(self):
        for k,v in [('ticks',279),('geometry_sha256',pin('q')),('condition_hidden',False)]:
            d = self.proof()
            d['contrast']['requests'][0][k] = v
            with self.assertRaises(ValueError):
                e.check('X',d,pin(d))

    def test_no_reuse(self):
        views = fake()
        views[2]['sensor'] = read(HERE/'train-views.json')[0]['sensor']
        with self.assertRaises(ValueError):
            e.run(views)
        d = self.proof()
        d['contrast']['training']['complete'] = False
        with self.assertRaises(ValueError):
            e.check('X',d,pin(d))


if __name__=='__main__':
    unittest.main()
