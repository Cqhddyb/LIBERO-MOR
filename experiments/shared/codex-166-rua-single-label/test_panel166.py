import unittest

import exam166 as x
from exam166 import old, panel, single
import example164
import vla_diag_rua_intent_format as cli


class SingleLabel(unittest.TestCase):
    def test_only_labels_differ(self):
        mixed,old_text=old.p.frozen()
        roster,new_text=panel.frozen()
        self.assertEqual(len(set(single.keys('all'))),160)
        for part in ('pilot','rest'):
            for k,j in zip(old.keys(part),single.keys(part),strict=True):
                a,b=mixed['inputs'][k],roster['inputs'][j]
                self.assertEqual(b['mixed_key'],k)
                for name in ('rgb','first','group','intent','mode'):
                    self.assertEqual(a[name],b[name])
                before,after=old_text[k].splitlines(),new_text[j].splitlines()
                self.assertEqual((before[:-4],before[-1]),(after[:-4],after[-1]))
                self.assertNotIn(' | ',new_text[j])
                for full,short in zip(before[-3:-1],after[-3:-1],strict=True):
                    left,right=full.split(': ',1)
                    label=left.split(' | ')[int(b['mode']=='name')]
                    self.assertEqual(short,label+': '+right)

    def test_first_option(self):
        for menu in (old.mixed,single):
            doc=cli.control('first',menu)
            for key,text in menu.panel.frozen()[1].items():
                self.assertEqual(doc['answers'][key],example164.decide(text,None,None))
            for m in old.p.MODES:
                r=cli.score(doc,menu)['transfer'][m]
                self.assertEqual((r['single']['n'],r['both_orders']['n'],r['all_four']['n']),(32,0,0))

    def test_invalid_to_legal(self):
        a=cli.control('abstain');b=cli.control('direct',single)
        report=cli.compare(a,b)['mixed_to_single']['transfer']
        for m in old.p.MODES:
            self.assertEqual(report[m]['all']['legal'],dict(gained=64,both=0,neither=0,lost=0))
            self.assertEqual(report[m]['all']['action_changed'],0)
            self.assertEqual(report[m]['release']['correct']['gained'],32)
            self.assertEqual(report[m]['retain']['correct']['neither'],32)

    def test_legal_exchange(self):
        a=cli.control('direct');b=cli.control('delegate',single)
        report=cli.compare(a,b)['mixed_to_single']
        for m in old.p.MODES:
            for split,n in [('dev',16),('transfer',64)]:
                row=report[split][m]['all']
                self.assertEqual(row['legal']['both'],n)
                self.assertEqual(row['action_changed'],n)
                self.assertEqual(row['correct']['gained'],n//2)
                self.assertEqual(row['correct']['lost'],n//2)

    def test_crossed_or_partial(self):
        a=cli.control('first');b=cli.control('first',single)
        with self.assertRaises(ValueError):
            cli.compare(b,a)
        with self.assertRaises(ValueError):
            cli.compare(a,a)
        b['answers'].pop(next(iter(b['answers'])))
        with self.assertRaises(ValueError):
            cli.compare(a,b)

    def test_cannot_score_other_vocabulary(self):
        d=cli.control('direct',single)
        name=next(k for k,v in panel.frozen()[0]['inputs'].items() if v['mode']=='name')
        d['answers'][name]='A'
        with self.assertRaises(ValueError):
            cli.score(d,single)

    def test_mixed_pilot_not_reusable_as_single(self):
        a,_=x.card164.load()
        with self.assertRaises(ValueError):
            x.pilots(a)
        with self.assertRaises(ValueError):
            single.validate_rows(a['8b']['rows'],'pilot')
