import unittest

import gate177 as gate
import vla_diag_atlas_workspace_transfer as w


PROFILE = gate.previous.RESPONSE


def row(room,i,goal='ap',value=True,profile=PROFILE):
    trial = gate.base.sim.Trial(room+'--alphabet_soup--butter',i,goal)
    flags = {k:value for k in w.METRICS}
    flags.update(strict20=True if value else None,lost_by_end=False if value else None)
    return trial,profile,flags


class Transfer(unittest.TestCase):
    def test_direction_not_queue_order(self):
        values = [row('living',0,value=False),row('main',0),row('study',1),row('kitchen',3,value=False)]
        doc = w.measure(values,PROFILE)
        self.assertEqual(w.measure(values[::-1],PROFILE),doc)
        bs = doc['basket']['single']['same_layout']['metrics']
        self.assertEqual(bs['strict']['first_only'],1)
        self.assertEqual(bs['strict']['second_minus_first'],-1)
        self.assertEqual(bs['strict20']['eligible'],0)
        self.assertIsNone(bs['strict20']['second_minus_first'])
        self.assertEqual(doc['wooden_tray']['single']['changed_layout']['metrics']['strict']['second_only'],1)
        self.assertEqual(doc['basket']['dual']['eligible'],0)

    def test_no_substitution_for_missing_partner(self):
        pairs = [row('main',0,'ap-br'),row('living',0,'ar-bp'),row('kitchen',1),row('living',0)]
        doc = w.measure(pairs,PROFILE)
        self.assertEqual(doc['basket']['dual']['excluded'],dict(missing_first=1,missing_second=1))
        self.assertEqual(doc['basket']['single']['eligible'],0)
        self.assertEqual(doc['wooden_tray']['single']['excluded'],dict(missing_second=1))
        self.assertEqual(doc['basket']['dual']['same_layout']['request_pairs'],0)

    def test_response_gate_not_based_on_label(self):
        for x,y,label in ((None,PROFILE,'unknown_profile'),('1'*64,'1'*64,'off_profile'),
                          (PROFILE,'1'*64,'off_profile')):
            result = w.measure([row('main',0,profile=x),row('living',0,profile=y)],PROFILE)['basket']['single']
            self.assertEqual(result['eligible'],0)
            self.assertEqual(result['excluded'],{label:1})

    def test_duplicate_graph_or_missing_event(self):
        with self.assertRaises(ValueError):
            w.measure([row('main',0),row('main',1)],PROFILE)
        with self.assertRaises(ValueError):
            w.measure([row('main',0,profile='short')],PROFILE)
        bad = row('study',0)
        bad[2]['strict'] = None
        with self.assertRaises(ValueError):
            w.measure([bad],PROFILE)

    def test_incomplete_and_incompatible_plans(self):
        def fixture(room,seed=3):
            scene = room+'--alphabet_soup--butter'
            spec = dict(schema=w.core.VERSION,horizon=12,identity=dict(policy='f'*40,adapter='a'*64,reset_seed=seed),
                        starts=[dict(scene=scene,init=0,trace='6'*64,handover='7'*64,
                                     rgb=dict(agentview='8'*64,robot0_eye_in_hand='9'*64),
                                     profiles=dict.fromkeys(gate.bank.ASSIGNMENTS,PROFILE))])
            digest = w.core.digest(spec)
            return spec,digest,dict(plan_sha256=digest,rows=[])
        a,b = fixture('main'),fixture('living')
        partial = w.compare(a,b,PROFILE)
        self.assertFalse(partial['complete'])
        self.assertIsNone(partial['scores'])
        self.assertEqual(list(map(len,partial['missing'])),[6,6])
        for other in (a,fixture('living',seed=1)):
            with self.assertRaises(ValueError):
                w.compare(a,other,PROFILE)
