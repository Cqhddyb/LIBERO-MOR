from pathlib import Path
from tempfile import TemporaryDirectory
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tools290 as t


class External(unittest.TestCase):
    def test_complete_external_worker(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            fixture = root/'fixture'
            t.example(fixture)
            spec,items = t.private(t.parse(fixture/'host.json'))
            participant = t.pin('not a real worker')
            out = root/'answer'
            argv = [sys.executable,'-I','-B','-S',str(t.e.prior.HERE/'example283.py')]
            receipt = t.run(spec,participant,fixture/'times.zip',out,argv)
            doc = t.parse(out/'answers.json')
            card = t.grade(spec,items,participant,doc,receipt)['decision']
            self.assertEqual((card['queries'],card['references']),(20,24))
            self.assertEqual(card['menus']['forward']['fresh']['instruction']['both'],0)
            self.assertEqual(card['menus']['reversed']['fresh']['interrupted_strict'],2)
            with self.assertRaises(ValueError):
                t.run(spec,participant,fixture/'times.zip',out,argv)
            doc['events'][0]['answer']='D'
            with self.assertRaises(ValueError):
                t.grade(spec,items,participant,doc,receipt)

    def test_mixed_reset(self):
        obj,_ = t.synthetic()
        obj['starts'][0]['traces']['ap-br']['reset']=t.pin('other')
        with self.assertRaises(ValueError):
            t.private(obj)

    def test_mixed_camera(self):
        obj,_ = t.synthetic()
        row = obj['starts'][0]['traces']['ap-br']
        row['fresh'][0] = row['fresh'][1]
        with self.assertRaises(ValueError):
            t.private(obj)

    def test_unknown_finger(self):
        obj,_ = t.synthetic()
        obj['starts'][0]['traces']['ap-br']['fingers']['stray']='0'*560
        with self.assertRaises(ValueError):
            t.private(obj)
