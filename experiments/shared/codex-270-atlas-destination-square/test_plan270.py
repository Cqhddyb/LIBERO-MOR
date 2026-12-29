"""Static checks. No physics, policies or renderer."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan270 as plan
from plan270 import square as sq


class Design(unittest.TestCase):
    def test_scope(self):
        jobs,stamp = plan.locked()
        self.assertEqual(stamp, 'df2735ae2346206c99ad357a62624bbc71f49d59bd9f9fdd2964102d5c9ab1ba')
        self.assertEqual([j['slot'] for j in jobs[::2]],plan.source.physical()['passed'])
        self.assertEqual(len(jobs),350)
        self.assertEqual([j['goal'] for j in jobs],list(sq.SHARED)*175)
        self.assertEqual(plan.read(plan.HERE/'native.json')['plan'],stamp)
        self.assertEqual({sq.SCENES[j['scene']].arena for j in jobs[:8]},set(plan.p.SURFACES))

    def test_one_change(self):
        edges = list(sq.edges())
        self.assertEqual(len(set(edges)),4)
        for j in plan.locked()[0][::2]:
            s = sq.SCENES[j['scene']]
            for k,a,b in edges:
                x,y = (s.detail(t)['predicates'] for t in (a,b))
                self.assertEqual([i for i in range(2) if x[i]!=y[i]],[k])
                self.assertEqual((x[k][2],y[k][2]),('wooden_tray_1_contain_region','basket_1_contain_region'))

    def test_export(self):
        with TemporaryDirectory() as folder:
            name = plan.locked()[0][0]['scene']
            target = Path(folder)/'first'
            sq.export(name,target)
            for g in sq.GOALS:
                m = plan.read(target/g/'request.json')
                text = (target/g/'episode.bddl').read_bytes().decode()
                self.assertEqual((m,text),sq.SCENES[name].compile(0,g))
                if g in sq.SPLIT:
                    self.assertEqual((m,text),sq.tables.SCENES[name].compile(0,g))
                else:
                    ids = plan.p.parse(text)[':obj_of_interest']
                    self.assertEqual(len(ids),len(set(ids)))
            with self.assertRaises(FileExistsError):
                sq.export(name,target)

    def test_external_replacements(self):
        s = sq.SCENES[plan.locked()[0][0]['scene']]
        for i,g in [(True,'ap-bp'),(1,'ar-br'),(0,'ap'),(0,'bp-ap'),(0,'ar-ar')]:
            with self.assertRaises(ValueError):
                s.compile(i,g)
        m,text = s.compile(0,'ap-bp')
        for new in [text.replace('wooden tray','basket'),text.replace('slot_', 'offset_'),
                    text.replace('wooden_tray_1 porcelain','wooden_tray_1 wooden_tray_1 porcelain')]:
            with self.assertRaises(ValueError):
                plan.check(s,'ap-bp',dict(m,bddl_sha256=plan.sha(new.encode())),new)
        with self.assertRaises(ValueError):
            plan.overlap([])
