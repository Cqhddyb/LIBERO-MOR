import unittest

import contract255 as c
import train255 as t


def fake(h):
    batch = c.pilot(h)
    return dict(identity=c.identity(h),draws=batch,inputs=c.p.ARM_PINS[h],
                views=c.p.expected_views(h,batch),gradients=c.expected(batch),updates=0,
                loss=1.,norm=2.,token_pins={k:c.digest(k) for k in c.p.DEV if k != c.p.DEV[h]})


class TrainingContract(unittest.TestCase):
    def test_complete_roster(self):
        gates = [fake(h) for h in range(3)]
        self.assertEqual(c.verify_gates(gates),c.digest(gates))
        for h,g in enumerate(gates):
            self.assertEqual(len(g['views']),2)
            self.assertEqual(g['gradients']['nonzero_grad_elements'],70*32)
            self.assertEqual(g['identity']['fit'],c.p.controls(h))
            self.assertEqual(c.expected(c.positions(h))['time_slots'],46948)

    def test_mask_and_update_forgery(self):
        doc = fake(0)
        for forged in [dict(doc,updates=False),dict(doc,gradients=c.expected([[0,0]]*8)),
                       dict(doc,loss=float('nan')),dict(doc,views=[]),dict(doc,norm=0.)]:
            with self.assertRaises(ValueError):
                c.verify_gate(forged,0)

    def test_gate_not_transferable(self):
        with self.assertRaises(ValueError):
            c.verify_gates([fake(0)]*3)
        gates = [fake(h) for h in range(3)]
        gates[1]['token_pins'][c.p.DEV[0]] = c.digest('other')
        with self.assertRaises(ValueError):
            c.verify_gates(gates)

    def test_truncated_and_malformed_draws(self):
        row = [[i,k] for i,k in enumerate([0,1,65,180,225,226,230,234])]
        self.assertEqual(c.lengths(row),[10,10,10,10,10,9,5,1])
        for extra in [[0,235], [80,1], [False,2], [-1,0]]:
            with self.assertRaises(ValueError):
                c.lengths(row[:-1]+[extra])
        with self.assertRaises(ValueError):
            t.witness(row,[10]*8)

    def test_fit_needs_original_loss_and_six_real_grasps(self):
        yes, no = [True]*6+[False]*2, [True]*5+[False]*3
        self.assertTrue(c.fit_gate([2.]*8,[1.]*8,yes))
        self.assertFalse(c.fit_gate([2.]*8,[2.]*8,yes))
        self.assertFalse(c.fit_gate([2.]*8,[1.]*8,no))
        for bad in (yes[:7],[1]*8,yes+[False]):
            with self.assertRaises(ValueError):
                c.fit_gate([2.]*8,[1.]*8,bad)

    def test_train_witness_cannot_admit_earlier_schedule(self):
        g = fake(1)
        stream = c.positions(1)
        rec = dict(identity=g['identity'],gate=c.digest(g),inputs=g['inputs'],updates=300,
                   gradients=c.expected(stream),views=c.p.expected_views(1,stream),token_pins=g['token_pins'],
                   initial_fit=[2.]*8,final_fit=[1.]*8,snapshot=c.digest('trained'),noise=c.digest('seed'),
                   history_digest=c.digest('steps'))
        self.assertEqual(c.verify_training(rec,1,g),c.digest(rec))
        with self.assertRaises(ValueError):
            c.verify_training(dict(rec,gradients=c.expected(c.p.positions(1))),1,g)
        with self.assertRaises(ValueError):
            c.verify_training(dict(rec,snapshot=rec['identity']['base']),1,g)
