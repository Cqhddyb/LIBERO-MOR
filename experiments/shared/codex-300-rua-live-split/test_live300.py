"""Synthetic, fail-closed tests for a two-grant continuation; does not run physics."""
import copy
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import example300 as ex
from example300 import live,Demo,answer,h,wire


class Test(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.sim = Demo()
        self.reg = self.sim.registration()

    def run_it(self,values=('false','true'),hook=lambda:None):
        answers = iter(values)
        def ask(line):
            hook()
            return answer(line,next(answers))
        return live.run(self.root,self.reg,self.sim,ask)

    def test_cross(self):
        matrix = {}
        for goal,initial,retry,basket in itertools.product(h.base.GOALS,h.base.GOALS,live.VALUES,live.VALUES):
            with self.subTest(case=(goal,initial,retry,basket)), tempfile.TemporaryDirectory() as d:
                sim = Demo(initial)
                reg = sim.registration(goal)
                calls = []
                def ask(line):
                    i = len(calls)
                    self.assertEqual(sim.tick,280*(i+1))
                    self.assertEqual(sim.owner,'supervisor')
                    self.assertEqual(len(sim.operations),i+1)
                    txt = json.loads(line)['text']
                    self.assertIn('User: '+h.instruction(sim.objects,goal)+'.',txt)
                    self.assertIn(live.FIELDS[i],txt)
                    self.assertNotIn(live.FIELDS[1-i],txt)
                    # Same artificial images and user => identical bits, regardless of prior operation.
                    self.assertEqual(matrix.setdefault((goal,i),h.sha(line)),h.sha(line))
                    calls.append(txt)
                    return answer(line,(retry,basket)[i])
                row = live.run(d,reg,sim,ask)
                dest = 'r' if basket=='true' else 'p'
                arm,ops = h.route(initial,(retry=='true',dest))
                self.assertEqual(sim.operations,[('first',initial[1]),*ops])
                self.assertEqual(row['arm'],arm)
                success = (retry=='true')==(goal!=initial) and dest==goal[-1]
                for k in ('strict','witnessed','low_impact'):
                    self.assertIs(row['outcome'][k],success)
                self.assertEqual(sim.reads,[280,280,560,560])
                self.assertEqual(sim.tick,840)
                self.assertEqual(row['simulated_us'],42_000_000)
                self.assertNotEqual(*[q['rgb'] for q in row['decisions']])
                self.assertTrue(live.verify(reg,json.loads((Path(d)/sim.session/'sealed.json').read_bytes())))

    def test_pipe(self):
        self.assertEqual(ex.smoke()['arm'],'keep')

    def test_invalid_stops_first(self):
        row = self.run_it(['False'])
        self.assertEqual((row['simulated_us'],row['arm'],self.sim.reads),(14_000_000,None,[280,280]))
        self.assertFalse((self.root/self.sim.session/'grant1.json').exists())

    def test_invalid_stops_second(self):
        row = self.run_it(['true','INVALID'])
        self.assertEqual((row['simulated_us'],row['outcome'],len(self.sim.operations)),(28_000_000,None,2))
        self.assertFalse((self.root/self.sim.session/'grant2.json').exists())

    def test_spent(self):
        with self.assertRaises(TimeoutError):
            live.run(self.root,self.reg,self.sim,lambda _:(_ for _ in ()).throw(TimeoutError()))
        with self.assertRaises(FileExistsError):
            live.run(self.root,self.reg,Demo(),lambda _:self.fail('duplicate question'))
        self.assertTrue((self.root/self.sim.session/'retry_first.issued').is_file())

    def test_wrong_reply(self):
        with self.assertRaises(ValueError):
            live.run(self.root,self.reg,self.sim,lambda _:wire.encode(dict(question=h.pin(0),answer='true'))+b'\n')
        self.assertEqual(self.sim.tick,280)

    def test_different_camera(self):
        pair = self.sim.images
        it = iter([pair,pair[::-1]])
        self.sim.capture = lambda:next(it)
        with self.assertRaises(ValueError):
            self.run_it(hook=lambda:self.fail('corrupt image asked'))

    def test_drift_during_decision(self):
        with self.assertRaises(ValueError):
            self.run_it(hook=lambda:self.sim.sites.clear())

    def test_owner(self):
        def execute(token,op,ack):
            Demo.execute(self.sim,'someone else',op,ack)
        self.sim.execute = execute
        with self.assertRaises(ValueError):
            self.run_it()

    def test_partial(self):
        self.sim.execute = lambda *a:None
        with self.assertRaises(ValueError):
            self.run_it()

    def test_lossy(self):
        def execute(token,op,ack):
            Demo.execute(self.sim,token,op,lambda u,v:ack(h.IDLE,v))
        self.sim.execute = execute
        with self.assertRaises(ValueError):
            self.run_it()

    def test_bad_evidence(self):
        def evidence():
            self.sim.events[2][2] = None
            return Demo.evidence(self.sim)
        self.sim.evidence = evidence
        with self.assertRaises(ValueError):
            self.run_it()

    def test_tamper(self):
        row = self.run_it()
        for path,v in ((('decisions',0,'value'),'true'),(('returns',2,'confirmed'),279),
                       (('decisions',1,'ready_ns'),1),(('decisions',0,'boundary'),h.pin('old')),
                       (('returns',1,'end','owner'),'robot'),(('returns',1,'elapsed_ns'),True),
                       (('decisions',0,'question'),row['decisions'][1]['question']),
                       (('simulated_us',),42e6),(('wall_ns',),1),(('arm',),'both')):
            d = copy.deepcopy(row)
            p = d
            for k in path[:-1]:
                p = p[k]
            p[path[-1]] = v
            with self.subTest(path=path), self.assertRaises(ValueError):
                live.verify(self.reg,d)


if __name__=='__main__':
    unittest.main()
