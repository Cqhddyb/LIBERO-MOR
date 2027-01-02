"""Offline kit tests. No policy requests; qualification signals are explicitly flagged."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_drawer_kit as kit


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat, _ = kit.catalog()
        cls.plan = kit.register(cls.cat, '1'*64, 'direct')
        cls.pin = kit.pin(cls.plan)

    def fixture(self):
        return dict(plan=self.pin, trials=[dict(job,sim_us=14000000,commands=kit.pin(i),
                    signals=deepcopy(self.cat['starts'][i//2]['controls'][i%2]),
                    policy_wait_ns=1_000_000_000,control_wall_ns=12_000_000_000)
                    for i,job in enumerate(self.plan['jobs'])])

    def run_log(self, doc):
        return kit.evaluate(self.cat,self.plan,self.pin,doc)

    def test_fixture_marked(self):
        x = self.run_log(self.fixture())
        self.assertEqual((x['trials'],x['both']['strict'],x['matching_controls']),(12,6,12))
        self.assertEqual(x['control_wall_ns']-x['sim_ns'],-24_000_000_000)
        self.assertFalse(x['verified_simulation'])
        self.assertEqual(x['policy_wait_ns'],12_000_000_000)

    def test_same_act(self):
        x = self.fixture()
        for i in range(0,12,2):
            for key in ('signals','commands'):
                x['trials'][i+1][key] = x['trials'][i][key]
        y = self.run_log(x)
        self.assertEqual((y['counts']['strict'],y['foil_counts']['strict'],y['both']['strict']),(6,6,0))
        self.assertTrue(all(q['same_commands'] for q in y['pairs']))

    def test_wait(self):
        x = self.fixture()
        for i,t in enumerate(x['trials']):
            t['signals'] = self.cat['starts'][i//2]['controls'][2]
        y = self.run_log(x)
        self.assertEqual([y['counts'][k] for k in ('returned20','native_guard20','low_impact')],[12,12,0])
        self.assertEqual(kit.controls(self.cat)['idle'],0)
        self.assertIsNone(kit.controls(self.cat)['policy_score'])

    def test_one_brush(self):
        x = self.fixture()
        x['trials'][0]['signals'][5][5] |= 16
        y = self.run_log(x)
        self.assertEqual(y['both'],dict(strict=5,low_impact=6))
        self.assertEqual(y['matching_controls'],11)
        x['trials'][0]['signals'][5][3] = 5001
        self.assertEqual(self.run_log(x)['both']['low_impact'],5)

    def test_loss_after_return(self):
        x = self.fixture()
        x['trials'][0]['signals'][-1][5] = 1
        r = self.run_log(x)['rows'][0]['grade']
        self.assertTrue(r['restore_lost'])
        self.assertFalse(r['returned20'] or r['strict'])

    def test_complete(self):
        for what in ('missing','shift','extra','identity','screen','signals','sim_us','policy_wait_ns','commands'):
            x = self.fixture()
            t = x['trials']
            if what == 'missing':
                t.pop()
            elif what == 'shift':
                t.reverse()
            elif what == 'extra':
                t[0]['note'] = 1
            elif what == 'identity':
                t[0] = t[1]
            elif what == 'signals':
                t[0]['signals'].pop()
            else:
                t[0][what] = False
            with self.subTest(what=what),self.assertRaises(ValueError):
                self.run_log(x)

    def test_new_registration(self):
        other = kit.register(self.cat,'1'*64,'hybrid')
        self.assertFalse({x['key'] for x in self.plan['jobs']} & {x['key'] for x in other['jobs']})
        with self.assertRaises(ValueError):
            kit.evaluate(self.cat,other,self.pin,self.fixture())

    def test_duplicate(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'doc.json'
            f.write_bytes(b'{"x":1,"x":1}')
            with self.assertRaises(ValueError):
                kit.load(f)
            with self.assertRaises(FileExistsError):
                kit.save(f,{})

    def test_portable(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            z = root/'kit.zip'
            report = kit.export(z)
            self.assertEqual(report,kit.export(root/'same.zip'))
            self.assertEqual(report['files'],19)
            with self.assertRaises(FileExistsError):
                kit.export(z)
            with ZipFile(z) as archive:
                archive.extractall(root)
            def cmd(*args):
                return subprocess.run([sys.executable,'-B','-I','-S','vla_diag_drawer_kit.py',*args],cwd=d,
                                      stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertEqual(json.loads(cmd('example').stdout),kit.controls(self.cat))
            self.assertEqual(json.loads(cmd('register','1'*64,'direct','plan.json').stdout)['plan'],self.pin)
            log = self.fixture()
            kit.save(root/'test.json',log)
            self.assertEqual(json.loads(cmd('score','plan.json','test.json','--pin',self.pin).stdout),self.run_log(log))
            next(root.glob('*.bddl')).write_bytes(b'x')
            self.assertNotEqual(cmd('example').returncode,0)
            print('ZIP',report['sha256'])


if __name__ == '__main__':
    unittest.main()
