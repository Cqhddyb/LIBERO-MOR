"""No simulator, no participant model. Check the host, physical references and refusal path."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_fresh as app
from vla_diag_rua_fresh import h, pin, v1, api
from capture305 import FreshPair, verify_camera
import example300 as ex


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.opened = self.closed = 0
        self.sim = ex.Demo()
        self.render = lambda r: ex.Demo.capture(self.sim)
        self.camera = FreshPair(self.sim, self.factory, lambda r: self.render(r))

    @contextmanager
    def factory(self):
        self.opened += 1
        try:
            yield object()
        finally:
            self.closed += 1

    def exchange(self, *values):
        answers = iter(values)
        self.sim.capture = self.camera.capture
        start = h.clock()
        with TemporaryDirectory() as d, self.camera as cam:
            doc = api.run(d, self.sim.registration(), self.sim, lambda p: ex.answer(p, next(answers)))
        row = dict(camera=cam.evidence(), elapsed_ns=h.clock()-start, reset_ns=1, receipt=doc)
        self.assertEqual((self.opened, self.closed), (1,1))
        self.assertEqual(verify_camera(row), sum(x['camera_ns'] for x in doc['decisions'])+cam.close_ns)
        return row

    def test_live(self):
        row = self.exchange('false','true')
        self.assertEqual(self.sim.reads,[280,280,560,560])
        self.assertTrue(row['receipt']['outcome']['witnessed'])
        self.assertNotEqual(row['camera']['productions'][0]['rgb'], row['camera']['productions'][2]['rgb'])
        with self.assertRaises(ValueError):
            self.camera.capture()
        with self.assertRaises(ValueError):
            self.camera.__enter__()

    def test_stop_first(self):
        row = self.exchange('INVALID')
        self.assertEqual((self.sim.tick,self.sim.reads),(280,[280,280]))
        self.assertIsNone(row['receipt']['outcome'])

    def test_stop_second(self):
        row = self.exchange('true','INVALID')
        self.assertEqual((self.sim.tick,self.sim.reads),(560,[280,280,560,560]))
        self.assertIsNone(row['receipt']['outcome'])

    def test_corrupt_ledger(self):
        row = self.exchange('true','false')
        for f in [lambda c:c.update(hits=1), lambda c:c.update(close_ns=row['elapsed_ns']),
                  lambda c:c['productions'].pop(), lambda c:c['productions'].reverse(),
                  lambda c:c['productions'][2].update(created=True), lambda c:c['productions'][1].update(ns=True),
                  lambda c:c['productions'][1].update(ns=row['elapsed_ns']),
                  lambda c:c['productions'][3].update(rgb=c['productions'][0]['rgb'])]:
            changed = deepcopy(row)
            f(changed['camera'])
            with self.assertRaises(ValueError):
                verify_camera(changed)

    def test_partial(self):
        self.sim.tick = 280
        with self.camera as cam:
            cam.capture()
        with self.assertRaises(ValueError):
            cam.evidence()

    def test_witness_changed(self):
        self.sim.tick = 280
        with self.camera as cam:
            a,b = cam.capture()
            self.render = lambda r:(b,a)
            with self.assertRaises(ValueError):
                cam.capture()
            with self.assertRaises(ValueError):
                cam.capture()
        self.assertEqual((self.opened,self.closed),(1,1))
        with self.assertRaises(ValueError):
            cam.evidence()

    def test_time_moved(self):
        def move(r):
            self.sim.tick += 1
            return ex.Demo.capture(self.sim)
        self.render = move
        self.sim.tick = 280
        with self.assertRaises(ValueError), self.camera as cam:
            cam.capture()
        self.assertEqual((self.opened,self.closed),(1,1))

    def test_aborted_after_good_reads(self):
        self.sim.tick = 280
        with self.assertRaises(RuntimeError), self.camera as cam:
            cam.capture()
            cam.capture()
            raise RuntimeError('worker timed out')
        with self.assertRaises(ValueError):
            cam.evidence()
        self.assertEqual((self.opened,self.closed),(1,1))

    def test_thread_and_owner(self):
        self.sim.tick = 280
        with self.camera as cam, ThreadPoolExecutor(1) as worker:
            with self.assertRaises(ValueError):
                worker.submit(cam.capture).result()
            self.sim.owner = 'skill'
            with self.assertRaises(ValueError):
                cam.capture()
        self.assertEqual(self.opened,0)

    def test_wrong_session(self):
        self.sim.tick = 280
        self.sim.session = pin('another reset')
        with self.assertRaises(ValueError), self.camera as cam:
            cam.capture()
        self.assertEqual(self.opened,0)


class Plans(unittest.TestCase):
    def test_profile(self):
        old = v1.freeze('selftest',None,None)
        new = app.freeze('selftest',None,None)
        app.check_plan(new,pin(new))
        self.assertNotEqual(pin(old),pin(new))
        for plan in (old,dict(new,ids=[0]),dict(new,camera=dict(new['camera'],pixel_hits=1))):
            with self.assertRaises(ValueError):
                app.check_plan(plan,pin(plan))

    def test_external_worker(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()/'worker'
            path.write_bytes(b'test')
            for name,n in [('dev',16),('transfer',584)]:
                plan = app.freeze(name,pin('example'),path)
                self.assertEqual(len(plan['ids']),n)
                app.check_plan(plan,pin(plan))
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                app.check_plan(app.freeze('transfer',pin('example'),path),pin(plan))

    def test_one_use(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'one'
            argv = [sys.executable,'-B','-I','-S',app.__file__,'freeze','--panel','selftest','--out',str(out)]
            lock = subprocess.check_output(argv).decode().strip()
            app.check_plan(v1.read(out/'plan.json'),lock)
            self.assertNotEqual(subprocess.run(argv,capture_output=True).returncode,0)
            self.assertFalse((out/'spent.json').exists())

    def test_old_controls(self):
        import audit300
        bank, roster = audit300.reference(), v1.p.public()
        rows = v1.read(v1.HERE/'selftest.json')['records']
        for i,row in enumerate(rows):
            start = 4*(i//2)
            group = bank[start:start+4]
            app.control(roster[i],row,group)
            with self.assertRaises(ValueError):
                app.control(roster[i],dict(row,physical=pin('not what ran')),group)
            if i >= 2:
                fake = deepcopy(row)
                fake['receipt']['outcome']['strict'] = not fake['receipt']['outcome']['strict']
                with self.assertRaises(ValueError):
                    app.control(roster[i],fake,group)


if __name__ == '__main__':
    unittest.main()
