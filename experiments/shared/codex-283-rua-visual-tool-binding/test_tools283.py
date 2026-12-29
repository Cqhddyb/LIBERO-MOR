"""Offline transport and independent score checks. All image data is synthetic."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import tools283 as t
from test_binding283 import samples


def artificial():
    refs = samples()
    images = {}
    for j,r in enumerate(refs):
        for k in (0,1):
            parts = [bytes([5+4*(j//4)+2*k+cam])*t.api.SIZE for cam in range(2)]
            pair = [t.sha(p) for p in parts]
            images[t.image_key(pair)] = b''.join(parts)
            r['rgb'][k] = pair
    return t.exam.schedule(refs,'dev'),refs,images


class TestOffline(unittest.TestCase):
    def test_external_run(self):
        plan,refs,images = artificial()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            dst = root/'answer'
            with ZipFile(root/'rgb.zip','x') as z:
                for key,raw in images.items():
                    z.writestr(key,raw)
            participant = t.pin('constant A')
            argv = [sys.executable,'-B','-I','-S',str(t.HERE/'example283.py')]
            data = t.load_images(plan,root/'rgb.zip')
            seal = t.run(plan,participant,data,dst,argv,15)
            doc = t.exam.read(dst/'answers.json')
            card = t.grade(plan,refs,participant,doc,seal)['card']
            self.assertEqual(card['distinct'],40)
            self.assertEqual(card['menus']['forward']['real']['selected_correct'],4)
            with self.assertRaises(FileExistsError):
                t.run(plan,participant,data,dst,argv,15)
            for wrong in [dict(doc,events=doc['events'][:-1]),dict(doc,events=doc['events'][::-1]),
                          dict(doc,participant=t.pin('substitute'))]:
                with self.assertRaises(ValueError):
                    t.grade(plan,refs,participant,wrong,t.pin(wrong))
            doc['events'][0]['answer'] = 'B'
            with self.assertRaises(ValueError):
                t.grade(plan,refs,participant,doc,seal)

    def test_counts(self):
        plan,refs,images = artificial()
        q = plan['requests'][0]
        wrong = dict(images)
        wrong[t.image_key(q['images'])] = bytes(t.api.SIZE*2)
        with self.assertRaises(ValueError):
            t.choose(wrong,q)
        log = dict(calls=[dict(question=r['key'],logits=[1.,0.,0.,0.]) for r in plan['requests']])
        card = t.api.card(refs,{r['key']:'A' for r in plan['requests']})
        t.independent(refs,plan,log,card)
        fake = deepcopy(card)
        fake['menus']['reversed']['real']['by_goal']['split']['both'] += 1
        with self.assertRaises(ValueError):
            t.independent(refs,plan,log,fake)
