from collections import Counter
from pathlib import Path
import tempfile
import unittest

import plan187 as p
from plan187 import low


class Candidate(unittest.TestCase):
    def test_reference_and_counts(self):
        plan,pin = p.locked()
        self.assertEqual(pin,'66fc5b55eb67d824d26a4d952ac4361c4aa4691c1580ba589384f00b1f757c6d')
        self.assertEqual(plan['manifest'],low.manifest())
        self.assertEqual(len(p.bank.SCENES),180)
        self.assertEqual(len(set(p.bank.SCENES)&set(low.SCENES)),0)
        self.assertEqual([x['scene'] for x in plan['jobs'][:4]],
            [f'{w}--{r}--chocolate_pudding--cream_cheese' for w in p.TABLES for r in p.ALT])
        self.assertEqual(Counter((s.arena,s.receiver) for s in low.SCENES.values()),
                         {(w,r):45 for w in p.TABLES for r in p.ALT})

    def test_same_layout_even_when_reflected(self):
        pairs = {}
        for s in low.SCENES.values():
            coords = [s.start(4)['slots_mm'][k] for k in s.objects]
            self.assertEqual(pairs.setdefault((s.a,s.b),coords),coords)
        self.assertEqual(len(pairs),45)
        self.assertEqual(len({str(v) for v in pairs.values()}),2)

    def test_unknown_or_mismatched(self):
        s = next(iter(low.SCENES.values()))
        for i in (-1,True,5):
            with self.assertRaises(ValueError):
                s.start(i)
        for t,r in (('main','basket'),('floor','plate')):
            with self.assertRaises(ValueError):
                low.LowScene(t,s.a,s.b,r)
        with self.assertRaises(ValueError):
            low.LowScene('floor',s.b,s.a,'basket')
        row,text = s.compile(0,'ap-br')
        for k,v in [('receiver','wooden_tray'),('goal','ar-bp'),('seed',9),('semantic_id','2'*64)]:
            with self.assertRaises(ValueError):
                p.check(dict(row,**{k:v}),text)

    def test_export_new_only(self):
        s = next(iter(low.SCENES.values()))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'episode'
            with self.assertRaises(ValueError):
                low.export('../','0','ap',path)
            self.assertFalse(path.exists())
            row = low.export(s.id,0,'bp',path)
            p.check(row,(path/'episode.bddl').read_text())
            self.assertEqual(p.read(path/'request.json'),row)
            with self.assertRaises(FileExistsError):
                low.export(s.id,0,'ar',path)
