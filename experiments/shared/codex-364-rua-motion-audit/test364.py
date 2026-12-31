import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_motion_audit as m


class Motion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {x['id']:x for x,_ in m.published()}

    def test_public_cases(self):
        cards = [m.audit(x) for x in self.rows.values()]
        self.assertEqual([c['confirmed_ticks'] for c in cards],[1,11,1,13])
        self.assertEqual([c['extra_final_holds'] for c in cards],[0,10,0,9])
        self.assertEqual([c['tracking']['tool_ok_outside_intended'] for c in cards],[True,False,False,False])
        self.assertTrue(all(c['task_score'] is None for c in cards))

    def test_command_loss_and_servo_lag_are_not_the_same(self):
        x = copy.deepcopy(self.rows['fingers'])
        row = x['executed'][0]
        row['applied'][-1] = 0.
        row['measured'] = row['applied'].copy()
        r = m.audit(x)
        self.assertEqual(r['changes_at_planned_ticks']['minus'],1)
        self.assertTrue(r['tracking']['applied']['both'])
        self.assertFalse(r['tracking']['intended']['both'])

    def test_extra_hold_vs_changed(self):
        x = copy.deepcopy(self.rows['reach'])
        x['executed'][1]['applied'][0]=.1
        r = m.audit(x)
        self.assertEqual((r['extra_final_holds'],r['extra_other']),(9,1))

    def test_nonzero_start_and_partial(self):
        x = copy.deepcopy(self.rows['sequence'])
        x.update(start_tick=100,executed=x['executed'][:2],reported_steps=2,tool_ok=False,terminal='truncated')
        for s in x['executed']:
            s['tick']+=100
        r = m.audit(x)
        self.assertIsNone(r['tracking'])
        self.assertEqual(r['unconfirmed_planned_ticks'],2)

    def test_unknown_is_terminal_and_not_a_negative(self):
        x = copy.deepcopy(self.rows['reach'])
        x.update(terminal='unknown_execution',reported_steps=None,tool_ok=None)
        r = m.audit(x)
        self.assertFalse(r['retry'])
        for key in ('remaining_ticks','tracking','task_score'):
            self.assertIsNone(r[key])
        x['tool_ok']=False
        with self.assertRaises(ValueError): m.audit(x)

    def test_bad_ledgers(self):
        for mutate in (lambda x:x.update(schema='osc'),lambda x:x.update(reported_steps=True),
                       lambda x:x.update(budget=0),lambda x:x['axes'][0].update(name='plus'),
                       lambda x:x['axes'][1].update(unit='deg'),lambda x:x['axes'][1].update(tolerance=-1),
                       lambda x:x['executed'][0]['applied'].pop(), lambda x:x['executed'][0].update(tick=2),
                       lambda x:x['executed'][0].update(sim_s=1),lambda x:x['planned'][0].append(3),
                       lambda x:x['executed'][0]['measured'].__setitem__(1,float('nan')),
                       lambda x:x['executed'][0].update(status='unknown')):
            x=copy.deepcopy(self.rows['fingers'])
            mutate(x)
            with self.assertRaises(ValueError): m.audit(x)
        with self.assertRaises(ValueError): json.loads('{"a":0,"a":1}',object_pairs_hook=m.unique)

    def test_equality_at_tolerance(self):
        x=copy.deepcopy(self.rows['fingers'])
        x['planned'][0]=[0.]*9
        x['executed'][0]['measured']=[a['tolerance'] for a in x['axes']]
        self.assertTrue(m.audit(x)['tracking']['intended']['both'])


if __name__=='__main__':
    unittest.main()
