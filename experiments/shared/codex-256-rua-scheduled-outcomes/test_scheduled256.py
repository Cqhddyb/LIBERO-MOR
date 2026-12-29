import copy
from itertools import product
from pathlib import Path
import sys
import unittest

import independent256 as independent

HERE = Path(__file__).resolve().parent
if not (HERE/'vla_diag_rua_scheduled.py').exists():
    sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_scheduled as audit


def data():
    return (audit.read(HERE/'transfer-plan.json'),audit.read(HERE/'transfer-ledger.json'))


def score(p,d):
    return audit.score(p,d,plan_pin=audit.digest(p),ledger_pin=audit.digest(d))


class TestScheduled(unittest.TestCase):
    def test_exhaustive_two_pair_completions(self):
        for a,b,c,d in product((None,False,True),repeat=4):
            pairs = [(a,b),(c,d)]
            self.assertEqual(audit.bounds(pairs),independent.enumerate_bounds(pairs))

    def test_tied_rates_hide_turnover(self):
        r = audit.bounds([(True,False),(False,True)])
        self.assertEqual((r['changed'],r['net']),([2,2],[0,0]))
        for pairs in [[],[(None,0)], [('unknown',True)]]:
            with self.assertRaises(ValueError):
                audit.bounds(pairs)

    def test_published_runs(self):
        self.assertEqual(independent.verify(),independent.PIN)
        for name in ('development','transfer'):
            p,d,c = [audit.read(HERE/f'{name}-{k}.json') for k in ('plan','ledger','card')]
            self.assertEqual(score(p,d),c)

    def test_new_opportunities(self):
        c = score(*data())['paired']
        self.assertEqual(c['physical']['net'],[0,2])
        self.assertEqual(c['physical_common']['net'],[0,0])
        self.assertEqual(c['strict_in_time']['net'],[2,2])
        self.assertEqual(c['newly_accepted'],dict(true_done=1,true_failed=1,missed_success=4))
        self.assertEqual(c['transitions']['truncated->missed_success'],2)

    def test_unknowns_never_become_failed(self):
        p,d = data()
        for row in d['rows']:
            row.update(control_ns=None,grants=0,returns=0,direct_ticks=0)
            row['cost'].update(wall_ns=p['limit_ns'],ticks=0,strict=None,final=None,camera_ns=0,call_ns=0)
        c = score(p,d)
        self.assertIsNone(c['paired']['physical_common'])
        self.assertEqual(c['paired']['physical']['net'],[-8,8])
        self.assertIsNone(c['left']['clock']['strict_among_complete']['rate'])
        self.assertIsNone(c['left']['clock']['accepted_only']['failed_if_positive']['rate'])

    def test_bad_identity_or_order_even_with_recomputed_digest(self):
        for k in ('case','service','judge','shared','evidence'):
            p,d = data()
            d['rows'][0][k] = audit.digest('other') if k != 'evidence' else d['rows'][1][k]
            with self.assertRaises(ValueError):
                score(p,d)
        p,d = data()
        d['rows'][0],d['rows'][1] = d['rows'][1],d['rows'][0]
        with self.assertRaises(ValueError):
            score(p,d)
        p,d = data()
        d['rows'].pop()
        with self.assertRaises(ValueError):
            score(p,d)

    def test_unknown_cannot_receive_a_label(self):
        p,d = data()
        item = next(v for v in d['rows'] if v['cost']['strict'] is None)
        item['cost']['strict'] = False
        with self.assertRaises(ValueError):
            score(p,d)

    def test_late_answer_is_neither_a_negative_nor_a_positive(self):
        p,d = data()
        item = next(v for v in d['rows'] if v['cost']['final'] and v['cost']['final']['status']=='reply_expired')
        item['cost']['final']['choice'] = 'FAILED'
        with self.assertRaises(ValueError):
            score(p,d)

    def test_deadline_is_exclusive(self):
        p,d = data()
        r = d['rows'][0]
        f = r['cost']['final']
        f['reply_interval_ns'] += p['limit_ns'] - f['elapsed_ns']
        r['cost']['wall_ns'] = f['elapsed_ns'] = p['limit_ns']
        f['wall_reached'] = True
        with self.assertRaises(ValueError):
            score(p,d)
        f.update(status='reply_expired',choice=None)
        self.assertEqual(score(p,d)['right']['clock']['accepted']['n'],7)

    def test_at_limit_motion_keeps_label_not_credit(self):
        p,d = data()
        r = d['rows'][0]
        r['control_ns'] = p['limit_ns']
        r['cost'].update(wall_ns=p['limit_ns'],final=None)
        c = score(p,d)['paired']
        self.assertEqual((c['physical']['right'],c['strict_in_time']['right']),([6,6],[5,5]))

    def test_missing_ticket_bad_wait_or_writers(self):
        for k in ('final','camera_ns','grants','returns','direct_ticks','control_ns','delivered'):
            p,d = data()
            row = d['rows'][0]
            if k == 'delivered':
                row['cost']['final'][k] = 1
            elif k == 'final':
                row['cost'][k] = None
            elif k == 'camera_ns':
                row['cost'][k] = row['cost']['wall_ns']
            else:
                row[k] = False
            with self.assertRaises(ValueError):
                score(p,d)

    def test_fail_closed_on_reused_trial_or_changed_commitment(self):
        p,d = data()
        with self.assertRaises(ValueError):
            audit.score(p,d,plan_pin=audit.digest(p),ledger_pin=audit.digest('unknown'))
        p['pairs'][0]['left'] = p['pairs'][1]['left']
        with self.assertRaises(ValueError):
            audit.roster(p)
