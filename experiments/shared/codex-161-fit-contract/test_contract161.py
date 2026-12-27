from copy import deepcopy
import unittest

import numpy as np

import contract161 as c
from vla_diag_chunk_contract import check_chunk


class Contract(unittest.TestCase):
    def setUp(self):
        x = np.array([[.5, -1.],[-.25, 1.],[0., 1.]])
        y = x[[[0,1],[2,2]]]
        self.args = dict(commands=x,starts=[0,2],labels=y,decoded=y.copy(),mean=np.zeros(2),
                         std=np.ones(2),is_pad=[[False,False],[False,True]],gripper=1)

    def test_overlapping_windows(self):
        r = check_chunk(**self.args)
        self.assertEqual((r['positive'],r['executed_slots'],r['padded']),(2,3,1))

    def test_fails_closed(self):
        for field, val in [('starts',[2,2]),('starts',[-1,2]),('starts',[0.,2.]),('gripper',-1),
                           ('labels',np.flip(self.args['labels'],axis=1)),('is_pad',np.zeros((2,2),bool)),
                           ('std',np.zeros(2)),('mean',np.ones(2)),('decoded',-self.args['decoded'])]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_chunk(**dict(self.args,**{field:val}))

    def test_clipping_does_not_hide_errors(self):
        for x in (np.inf, np.nan, -1.01, 1.):
            self.args['decoded'][0,0,1] = x
            with self.assertRaises(ValueError):
                check_chunk(**self.args)

    def test_padded_labels_checked(self):
        self.args['labels'][-1,-1,0] = -1.
        with self.assertRaises(ValueError):
            check_chunk(**self.args)

    def test_no_action(self):
        from probe161 import no_target
        no_target({'action':None})
        for bad in [{}, {'action':0.}, {'action':np.zeros(7)}, {'action':None,'actions_id_pad':False}]:
            with self.assertRaises(ValueError):
                no_target(bad)

    def test_coverage(self):
        self.assertEqual(c.ids(0)+c.ids(1),list(range(len(c.inputs()))))
        w = c.weights()
        self.assertEqual(w['valid']+w['padded'],4800*50)
        self.assertEqual(w['valid'],sum(x['labels'] for x in w['by_phase'].values()))
        self.assertEqual(w['first'],80)
        self.assertEqual(sum(x['ticks'] for x in w['by_phase'].values()),235)

    def test_tampered_receipt(self):
        row = dict(c.expected(0),trace='ab'*32,state_error=0.,decoded_error=0.,label_error=0.)
        pilot = dict(plan=c.plan(0),pilot=None,rows=[row])
        c.verify(pilot,0)
        for key,val in [('positive',0),('decoded_error',1.1e-6),('token','ab'*32),('extra',False)]:
            doc = deepcopy(pilot)
            doc['rows'][0][key] = val
            with self.assertRaises(ValueError):
                c.verify(doc,0)
        with self.assertRaises(ValueError):
            c.verify(pilot,1,'cd'*32)

    def test_archive_if_present(self):
        if (c.HERE/'remaining.json').exists():
            self.assertEqual(c.recount(), c.p.read(c.HERE/'card.json'))
