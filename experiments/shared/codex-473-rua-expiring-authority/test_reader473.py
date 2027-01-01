"""No launches. Use artificial scheduling of an archived absolute pair and reject altered evidence."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import reader473 as r


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = r.b.d.originals()

    def fixture(self,expired):
        rows = []
        for row,_,_,units in self.cells:
            if row['end']!=150:
                continue
            x,y = map(r.prev.baseline,units)
            s = dict(handoff=150,mode='full',policy='last',window=40,task_ticks_left=30 if expired else 130,
                     status='slot_expired' if expired else 'active',authority_ticks_left=0 if expired else 40,
                     first_authorized_tick=None if expired else 151,changed_vs_no_reply=[0 if expired else 40,0])
            rows.append(r.paired(row,(y,y if expired else x,y),s))
        return rows

    def test_no_credit_for_expired_wins(self):
        g = r.summarize(self.fixture(True))
        self.assertEqual(g['active'],0)
        self.assertEqual(g['strict_success_without_authority'],16)
        self.assertEqual(g['vs_no_reply']['selected']['rescue'],0)
        self.assertIsNone(g['selected_on_splits']['rate'])

    def test_harms_not_rescues(self):
        rows = self.fixture(False)
        g = r.summarize(rows)
        self.assertEqual(g['vs_no_reply']['selected']['harm'],16)
        self.assertEqual(g['vs_no_reply']['opposite']['harm'],0)
        self.assertEqual(g['selected_on_splits']['rate'],0.)
        with self.assertRaises(ValueError):
            r.summarize(rows[1:]+rows[1:2])
        rows[0]['vs_no_reply']['selected']['strict_vs_no_reply'] = 'rescue'
        with self.assertRaises(ValueError):
            r.summarize(rows)

    def test_wrong_scope_or_delivery(self):
        x,y = map(r.prev.baseline,self.cells[0][3])
        with self.assertRaises(ValueError):
            r.effect(x,y,150,190,0)
        with self.assertRaises(ValueError):
            r.effect(x,y,150,160,10)
        for k in ('axes','state'):
            z = deepcopy(x)
            z['blocks'][15][k] = 'f'*64
            with self.assertRaises(ValueError):
                r.effect(x,z,150,190,0)

    def test_attestation(self):
        raw = json.loads(gzip.decompress((r.HERE/'treatments.json.gz').read_bytes()))
        unit = raw['units'][0]
        entry = r.read(r.HERE/'plan.json')['entries'][0]
        r.prev.witness(entry,unit,self.cells[entry['cell']])
        unit['blocks'][-1]['grip'] = 'f'*64
        with self.assertRaises(ValueError):
            r.prev.witness(entry,unit,self.cells[entry['cell']])

    def test_released(self):
        card = r.example()
        self.assertEqual(card,r.read(r.HERE/'summary.json'))
        self.assertEqual(len(card['rows']),128)
        self.assertIsNone(card['participant_score'])
        self.assertIn('Expired success',r.text_card(card))


if __name__=='__main__':
    unittest.main()
