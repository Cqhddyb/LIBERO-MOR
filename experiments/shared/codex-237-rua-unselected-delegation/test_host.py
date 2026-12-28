"""Use old answers and synthetic visible questions only. No physical or policy requests."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import exam237 as e


class TestHost(unittest.TestCase):
    def test_decode_both_rotations_no_host_fields(self):
        old = e.prior()
        settings = e.worker.profile()
        settings['sources'].pop('infer237.py')
        self.assertEqual(settings,old['model'])
        self.assertEqual(e.worker.unpack(e.worker.worker.synthetic())[0],0)
        api = e.api.api
        pixels = {api.digest(api.GRAY):api.GRAY}
        seen = set()
        for k,q in old['questions'].items():
            if q['rgb'][0] not in pixels:
                continue
            raw = api.payload(q,pixels)[:-1]
            self.assertEqual(e.sha(raw),old['packets'][k])
            self.assertEqual(e.worker.unpack(raw)[:3],(2,k,q['text']))
            seen.add(q['text'].split(': ')[-1])
        self.assertEqual(len(seen),6)

    def test_only_first_new_pair(self):
        gray = ['d'+str(i) for i in range(6)]
        def cell(x):
            return {('observed',i):str(x)+'_'+str(i) for i in range(6)} | {('gray',i):k for i,k in enumerate(gray)}
        cells = [cell(i) for i in range(6)]
        repeated = set().union(*(set(c.values()) for c in cells[:3]))
        self.assertEqual(e.split(cells,repeated),(2,sorted(set(cells[3].values())-repeated)))
        self.assertRaises(ValueError,e.split,cells[:3],repeated)
        self.assertRaises(ValueError,e.split,cells[:2],repeated)

    def test_reject_worker_drift_or_order_change(self):
        old = e.prior()
        doc,_ = e.test.load('2b','pilot')
        doc.pop('model')
        spec = dict(gate=old['gate'],worker=e.worker.profile(),pilot=[r['question'] for r in doc['rows']])
        doc['roster'] = e.pin(spec)
        # Rebind a copy of a historical test fixture to exercise the new reader, never write it.
        doc['gate']['profile'] = deepcopy(spec['worker'])
        with patch.object(e,'frozen',return_value=(spec,old['questions'],old['packets'])):
            self.assertEqual(e.verify('pilot',doc),e.pin(doc))
            for field in ['calls','rows']:
                other = deepcopy(doc)
                other[field].reverse()
                self.assertRaises(ValueError,e.verify,'pilot',other)
            other = deepcopy(doc)
            other['gate']['checks'][1]['tokens'] += 1
            self.assertRaises(ValueError,e.verify,'pilot',other)
            other['gate'] = deepcopy(doc['gate'])
            other['gate']['profile']['model'] = 'wrong'
            self.assertRaises(ValueError,e.verify,'pilot',other)

    def test_missing_or_changed_plan(self):
        with patch.object(e.pairs,'locked',side_effect=ValueError('not frozen')):
            e.material.cache_clear()
            self.assertRaises(ValueError,e.material)


if __name__=='__main__':
    unittest.main()
