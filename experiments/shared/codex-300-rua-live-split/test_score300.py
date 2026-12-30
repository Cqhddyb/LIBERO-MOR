"""Host and model logs, opposite placements, bad commands and counterfactual attribution."""
import copy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import score300 as s
from score300 import h,pin


class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = s.load('dev.json.gz')
        cls.log = s.load('dev-peer.json.gz')
        cls.table = h.judge.grid(s.audit.reference()[:32])

    def test_development(self):
        doc = s.report('dev')
        self.assertEqual(doc['physical']['digest'],'d728b2378479ef7dcf6d36542785cbdbcc18d1e0d8d953f0908cdc74ed0b94df')
        self.assertEqual(doc['model']['n'],32)
        self.assertEqual(doc['total']['second_ok'],16)
        self.assertEqual((doc['total']['rescuable_witnessed'],doc['total']['declined_witnessed']),(3,3))
        self.assertEqual(doc['paired']['witnessed']['same_instruction_both_starts'],0)

    def test_partial(self):
        q = s.public()[0]
        panel = self.table[q['slot'],q['goal'],q['initial']]
        for seq in (['INVALID'],['true','INVALID']):
            _,x = s.flags(q,dict(receipt=dict(decisions=[dict(value=k) for k in seq],outcome=None)),panel)
            self.assertFalse(x['witnessed'] or x['second_ok'] or x['command_ok'] or x['retry_gain_witnessed'])
            self.assertEqual(int(x['invalid_first'])+int(x['invalid_second']),1)
            self.assertEqual(x['second_asked'],len(seq)==2)
            self.assertEqual(x['retry'],len(seq)==2)

    def test_contrasts(self):
        hits = 0
        for q in s.public()[:16]:
            tab = self.table[q['slot'],q['goal'],q['initial']]
            for first in ('true','false'):
                for last in ('true','false'):
                    a = h.route(q['initial'],(first=='true','r' if last=='true' else 'p'))[0]
                    obs = dict(receipt=dict(decisions=[dict(value=b) for b in [first,last]],outcome=tab[a]))
                    state,x = s.flags(q,obs,tab)
                    other = 'keep' if a in ('keep','regrasp_a') else 'reroute_b'
                    delta = int(tab[a]['witnessed'])-int(tab[other]['witnessed'])
                    self.assertEqual(int(x['retry_gain_witnessed'])-int(x['retry_loss_witnessed']),delta)
                    hits += int(x['rescued_witnessed'])
        self.assertEqual(hits,3)

    def test_reordered_log(self):
        anchor = s.load('gate.json')['anchor']
        altered = copy.deepcopy(self.log)
        altered['calls'].reverse()
        s.peer.check(self.rows,altered,anchor)
        altered['calls'].pop()
        with self.assertRaises(ValueError):
            s.peer.check(self.rows,altered,anchor)

    def test_switched_roles(self):
        with self.assertRaises(ValueError):
            s.audit.audit(self.rows,'control')

    def test_concealed_drift(self):
        for k in ('physical','replay','receipt'):
            records = copy.deepcopy(self.rows)
            if k=='receipt':
                records[0][k]['outcome']['witnessed'] = not records[0][k]['outcome']['witnessed']
            elif k=='physical':
                records[0][k] = records[0]['replay']['physical'] = pin('different')
            else:
                records[0][k]['ticks'] = 839
            with self.assertRaises(ValueError):
                s.audit.audit(records,'dev')

    def test_omitted(self):
        with self.assertRaises(ValueError):
            s.audit.audit(self.rows[:-1],'dev')
        with self.assertRaises(ValueError):
            s.audit.audit(self.rows[:-1]+self.rows[:1],'dev')


if __name__=='__main__':
    unittest.main()
