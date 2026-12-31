"""Boundary semantics, binding, all six prefix checks and public reference panels."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import contact333 as c


def classify(prefix,closing=None):
    # Everything after the boundary is deliberately different.
    return c.before(prefix+'777',('1'*len(prefix) if closing is None else closing)+'000',
                    '0'*len(prefix)+'111',len(prefix))


class Timing(unittest.TestCase):
    def test_future_cannot_establish_a_grasp(self):
        for s in ('','77','7077','456'):
            p = classify(s)
            self.assertEqual(p['stage'],'unconfirmed')
            self.assertIsNone(p['first_three_step'])
            self.assertFalse(p['goal_seen'])
        self.assertEqual(classify('777')['first_three_step'],3)
        self.assertEqual(classify('777')['stage'],'bilateral')
        self.assertEqual(classify('7774')['stage'],'other_contact')
        self.assertIsNone(classify('')['last_touch_step'])
        for k in (-1,True,280):
            with self.assertRaises(ValueError):
                c.before('','','',k)

    def test_grip_gap(self):
        p = classify('77700','00011')
        self.assertEqual((p['stage'],p['last_touch_step'],p['no_touch_ms']),('gap_closed',3,100))
        self.assertEqual(classify('77700','11101')['stage'],'gap_opened')
        self.assertEqual(classify('777007')['stage'],'bilateral')

    def test_new_contact_vs_continuation(self):
        stream = dict(contact='777007777',goal='000000001')
        r = c.after(stream,5,True)
        self.assertEqual((r['next_touch_step'],r['recontact'],r['first_three_wholly_after']),(6,True,8))
        self.assertIsNone(c.after(stream,2,False)['recontact'])
        self.assertIsNone(c.after(stream,7,False)['first_three_wholly_after'])


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans,cls.items = c.inputs('341')

    def test_reference(self):
        stored = c.oc.read(c.HERE/'contact-cards.json')
        self.assertEqual(set(stored),set(c.EXAMPLES))
        for name in c.EXAMPLES:
            with self.subTest(name=name):
                report = c.example(name)
                self.assertEqual(report,stored[name])
                for field in c.PAIRS:
                    self.assertEqual(sum(report['comparisons'][field]['counts'].values()),report['requests'])
        item = stored['341']['by_request'][1]['CD']
        self.assertEqual(item['before']['no_touch_ms'],2500)
        self.assertFalse(item['after']['D']['recontact'])
        self.assertEqual(stored['hold1']['comparisons']['CD']['counts']['unchanged'],4)
        self.assertEqual(stored['hold2']['comparisons']['CD']['outcomes']['strict']['gain'],1)

    def test_mismatches_even_with_self_consistent_seal(self):
        for case in ('order','replay','missing','short','states','contact','closing','goal','illegal'):
            items = deepcopy(self.items)
            # The direct arm is not in either reported pair. It MUST still be checked.
            wire = next(w for w in items[0]['case']['transport']['arms'] if w['arm']=='direct')
            stream = items[0]['streams'][wire['key']]
            if case=='order':
                items.reverse()
            elif case=='replay':
                stream['replay'] = '0'*64
            elif case=='missing':
                del items[0]['streams'][wire['key']]
            elif case=='short':
                stream['states'].pop()
            elif case=='states':
                stream['states'][279] = '1'*64
            elif case=='illegal':
                stream['contact'] = '2'*280
            else:
                stream[case] = stream[case][:-1]+('4' if case=='contact' else '1')
            with self.subTest(case=case), self.assertRaises(ValueError):
                c.summarize(self.plans,items,c.pin(self.plans),c.pin(items))

    def test_divergence_boundary(self):
        items = deepcopy(self.items)
        key = next(w['key'] for w in items[1]['case']['transport']['arms'] if w['arm']=='direct')
        stream = items[1]['streams'][key]
        # Direct's first different action has index 140. Post-step 141 may differ; 140 may not.
        stream['states'][140] = '1'*64
        c.summarize(self.plans,items,c.pin(self.plans),c.pin(items))
        stream['states'][139] = '2'*64
        with self.assertRaises(ValueError):
            c.summarize(self.plans,items,c.pin(self.plans),c.pin(items))
