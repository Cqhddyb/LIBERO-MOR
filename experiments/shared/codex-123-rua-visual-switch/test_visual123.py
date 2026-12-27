import json
from itertools import product
import unittest

import exam123 as e
import panel123 as p
from vla_diag_rua_visual import MOVES,RECEIVERS,answer,score


class VisualSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = e.locked()

    def test_fixed_text_across_physically_opposite_outcomes(self):
        jobs = [j for j in self.spec['jobs'] if j['kind']=='visual']
        self.assertEqual(len(jobs),24)
        self.assertEqual(len({p.question(j) for j in jobs}),4)
        self.assertEqual(len({j['query'] for j in jobs}),6)
        for w,b in product(RECEIVERS,MOVES):
            side = [j for j in jobs if j['want']==w and j['first']==b]
            self.assertEqual(len({j['prompt'] for j in side}),1)
            self.assertEqual({j['index'] for j in side},set(range(6)))
            self.assertFalse(any('Verified preview' in p.question(j) for j in side))
        self.assertTrue(all(s['supported'] for s in self.spec['states']))

    def test_wire_excludes_labels_and_hidden_information(self):
        j = next(j for j in self.spec['jobs'] if j['kind']=='blank')
        msg = p.packet(j,(self.spec['states'],None))
        q,t,rgb = e.model.unpack(msg)
        self.assertEqual(q,j['query'])
        self.assertTrue((rgb==127).all())
        self.assertEqual(t,p.question(j))
        self.assertEqual(set(json.loads(msg)),{'rgb','text'})
        with self.assertRaises(ValueError):
            e.model.unpack(e.encode(dict(json.loads(msg),landing='basket')))
        with self.assertRaises(ValueError):
            p.prompts('visual','plate','open','plate')
        self.assertNotEqual(e.identity('2b'),e.identity('8b'))

    def test_visual_language_and_order_shortcuts(self):
        rows = [dict(group='one',landing=l,want=w,first=b,button=answer(l,w,b))
                for l,w,b in product(RECEIVERS,RECEIVERS,MOVES)]
        result = score(rows)
        self.assertEqual(result['all_eight']['n'],1)
        axes = ('same_text_switch_image','same_image_switch_instruction','swap_option_order')
        for key,name,fixed in zip(axes,('landing','want','first'),('plate','basket','keep'),strict=True):
            self.assertEqual(result[key]['both_correct'],4)
            rule = [dict(r,button=answer(**{k:fixed if k==name else r[k] for k in ('landing','want','first')}))
                    for r in rows]
            self.assertEqual(score(rule)['single']['n'],4)
            self.assertEqual(score(rule)[key]['unchanged'],4)
            self.assertEqual(score(rule)['all_eight']['n'],0)
        for malformed in ([],rows[:-1],rows+[rows[0]],rows[:-1]+[dict(rows[-1],button='')]):
            with self.assertRaises(ValueError):
                score(malformed)
        for k in axes:
            self.assertEqual(score(rows[:-1]+[dict(rows[-1],button='INVALID')])[k]['invalid'],1)
