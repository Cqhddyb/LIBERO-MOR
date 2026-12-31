"""Public receipts only. Real delivery commitments, no simulator or controller calls."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read_hold339 as audit
from read_hold339 import pin, HERE

SEAL = 'fdeebcb195da518d74f63ec5dbb5762240ff54b72878297eac38f93eb17e0ca6'
CARD = '2b300fa9dfa27bcd52a4b679a7b12d9bbeaeeae7ea14181502b4cf5521b1f16b'


class FeedbackReceipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = audit.load(HERE/'hold.json.gz')
        cls.card = audit.read(HERE/'hold-card.json')

    def test_recount(self):
        self.assertEqual(pin(self.card),CARD)
        self.assertEqual(audit.verify(self.raw,SEAL),self.card)
        a,b = (self.card['holds'][k] for k in ('1','2'))
        for condition in (a,b):
            relative = condition['strict_by_arm']['D']
            self.assertEqual((relative['both_pass'],relative['both_fail']),(3,1))
            self.assertEqual(condition['fixed_to_takeover_gains']['retained'],['2r'])
        self.assertTrue(all(p['ticks_different_command']==0 for p in a['comparisons']['hybrid_to_takeover']['pairs'].values()))
        delayed = b['comparisons']['hybrid_to_takeover']['pairs']['2r']
        self.assertEqual((delayed['first_command_difference'],delayed['strict']),(170,'gain'))

    def test_resealed_forgery(self):
        for mode in ('source','raw','wrong-arm','partial','duplicate','replay','choice','dy','live','clock'):
            doc = deepcopy(self.raw)
            rows = doc['trials']
            sensor,r = rows[0]['sensor'],rows[0]['trial']
            if mode=='source': sensor['source_ticks'][15]=150
            if mode=='raw': sensor['measured_dy'][1]+=0.001
            if mode=='wrong-arm': rows[0],rows[16]=rows[16],rows[0]
            if mode=='partial': rows.pop()
            if mode=='duplicate': rows[1]=rows[0]
            if mode=='replay': r['replay']=pin('fake')
            if mode=='choice': r['choice']['distances'][0]+=1
            if mode=='dy': r['dy'][1]=sensor['measured_dy'][1]
            if mode=='live': sensor['live'][15]=pin('bad')
            if mode=='clock': r['camera_ns'][15]=r['wire']['rows'][15]['ns']['packet']+1
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                audit.verify(doc,pin(doc))
