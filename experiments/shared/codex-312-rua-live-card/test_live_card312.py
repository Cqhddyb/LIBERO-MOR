"""Exercise the two original host self-tests and fabricated failures; no participant scoring."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_live_card as c


class LiveCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = c.example()
        folder,cls.lock,_ = c.SELFTEST[c.fresh.PROFILE]
        cls.ledger = c.v1.read(folder/'selftest.json')

    def test_no_selftest_score(self):
        for card in self.samples:
            self.assertIsNone(card['score'])
            self.assertIsNone(card['participant'])
            self.assertIn('No participant score',c.render(card))
            h = card['control']
            self.assertEqual((h['returned_on_tick'],h['issued'],h['unissued_after_invalid']),(9,9,3))
            self.assertEqual((h['first_invalid'],h['second_invalid'],h['complete_paths']),(1,1,2))
            self.assertEqual([r['questions'] for r in card['timing']['by_return'].values()],[4,3])

    def test_integer_sums(self):
        for card in self.samples:
            t = card['timing']
            outer,inner = t['inside_elapsed'],t['inside_control']
            self.assertEqual(sum(k['total'] for k in outer.values() if k is not None),t['elapsed']['total'])
            self.assertEqual(sum(k['total'] for k in inner.values()),outer['control']['total'])
            self.assertEqual(t['wall_minus_sim']['total'],outer['control']['total']-t['simulated']['total'])
            self.assertGreater(inner['blocked']['total'],0)
            self.assertIsNone(t['model_compute'])
            for k in ('camera','blocked','decision_other'):
                self.assertEqual(sum(g['charges'][k]['total'] for g in t['by_return'].values()),inner[k]['total'])
        old,new = [r['timing'] for r in self.samples]
        self.assertIsNone(old['inside_elapsed']['renderer_close'])
        self.assertIsNone(old['measured_pixel_hits'])
        self.assertEqual((new['renderer_instances'],new['measured_pair_productions'],new['measured_pixel_hits']),(4,14,0))
        for g in new['by_return'].values():
            self.assertEqual(sum(v['total'] for v in g['inside_camera'].values()),g['charges']['camera']['total'])

    def test_missing_is_not_zero(self):
        self.assertIsNone(c.stats([]))
        self.assertEqual(c.fraction(0,0),dict(n=0,yes=0,rate=None))
        self.assertEqual(c.fraction(0,3)['rate'],0.)
        self.assertRaises(ValueError,c.fraction,1,0)
        self.assertRaises(ValueError,c.fraction,True,2)
        self.assertEqual(c.stats(range(20))['p95'],18)

    def test_charge_tamper(self):
        for where in ('ready','grant','close','reuse','capture','cross'):
            with self.subTest(where=where):
                rows = deepcopy(self.ledger['records'])
                row = rows[0]
                doc = row['receipt']
                cam = row['camera']
                if where=='ready':
                    doc['decisions'][0]['ready_ns'] = doc['decisions'][0]['camera_ns']
                elif where=='grant':
                    doc['returns'][0]['elapsed_ns'] = doc['wall_ns']
                elif where=='close':
                    cam['close_ns'] = row['elapsed_ns']
                elif where=='reuse':
                    cam['hits'] = 1
                elif where=='capture':
                    cam['productions'][0]['ns'] = doc['decisions'][0]['camera_ns']
                else:
                    cam['productions'][0]['boundary'] = '0'*64
                self.assertRaises(ValueError,c.clocks,rows,c.fresh.PROFILE)
        self.assertRaises(ValueError,c.clocks,self.ledger['records'],c.v1.SCHEMA)

    def test_sealed_only(self):
        self.assertRaises(ValueError,c.card,self.ledger,'1'*64)
        for mode in ('skip','undelivered','reused'):
            x = deepcopy(self.ledger)
            if mode=='skip':
                x['records'] = x['records'][:-1]
            elif mode=='undelivered':
                x['records'][0]['receipt']['returns'].pop()
            else:
                x['records'][1] = x['records'][0]
            x['digest'] = c.pin(x['records'])
            self.assertRaises(ValueError,c.card,x,self.lock)

    def test_split_denominators(self):
        # Artificial counters: a requested rescue and a different loss at the selected destination.
        t = dict(n=4,retry=3,second_ok=2,second_asked=3,strict_not_witnessed=1,lost=1,ever=3)
        paired = {}
        for k in c.ENDPOINTS:
            t.update({k:1 if k=='witnessed' else 2,'rescued_'+k:1,'rescuable_'+k:2,
                      'retry_gain_'+k:1,'retry_loss_'+k:2})
            paired[k] = dict(same_instruction_both_starts=0,same_prefix_both_instructions=0,all_four=0)
        by_state = dict(ready=dict(n=1,retry=1),wrong_bin=dict(n=2,retry=2),unknown=dict(n=1,retry=0))
        d = c.diagnosis(dict(total=t,by_state=by_state,starts=1,pairs=2,paired=paired))
        self.assertEqual(d['decisions']['unresolved'],1)
        self.assertEqual(d['decisions']['second_destination']['n'],4)
        out = d['outcomes']['witnessed']
        self.assertEqual(out['rescued_at_requested_destination']['n'],2)
        self.assertEqual(out['retry_loss_at_chosen_destination'],2)
        self.assertEqual(out['same_instruction_both_dispatches']['n'],2)
        self.assertEqual(out['all_four']['n'],1)


if __name__=='__main__':
    unittest.main()
