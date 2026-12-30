"""No physics required. Test a new external identity using only synthetic ticks and actual pipes."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts'))
import vla_diag_rua_online as app
from vla_diag_rua_online import api,h,pin,wire,fixture
import example300 as ex


class Entry(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base = Path(d.name).resolve()
        self.prog = self.base/'program'
        self.prog.write_bytes(b'not executed')
        self.lock = app.freeze('selftest',None,None)

    def test_external(self):
        d = app.freeze('dev',pin('participant'),self.prog)
        t = app.freeze('transfer',pin('participant'),self.prog)
        self.assertEqual((len(d['ids']),len(t['ids'])),(16,584))
        self.assertEqual(d['ids']+t['ids'],list(range(600)))
        self.prog.write_bytes(b'different')
        other = app.freeze('dev',pin('participant'),self.prog)
        for alt in (other,app.freeze('dev',pin('someone else'),self.prog)):
            self.assertNotEqual(pin(d),pin(alt))
            self.assertNotEqual(app.registration(d,self.question(0),pin('state'))['session'],
                                app.registration(alt,self.question(0),pin('state'))['session'])

    def test_refuse(self):
        for args in [('dev',None,self.prog),('selftest',pin('model'),None),('dev',pin('x'),None),
                     ('transfer',pin('x'),Path(fixture.__file__)),('unknown',None,None)]:
            with self.assertRaises(ValueError):
                app.freeze(*args)
        with self.assertRaises(ValueError):
            app.registration(self.lock,self.question(4),pin('test'))

    def question(self,i):
        return dict(index=i,objects=['cup','bowl'],initial=h.base.GOALS[i//2%2],goal=h.base.GOALS[i%2])

    def test_handshake(self):
        seen = []
        with wire.worker([sys.executable,'-B','-I','-S',str(Path(fixture.__file__))],15) as ask:
            for i in range(4):
                q = self.question(i)
                sim = ex.Demo(q['initial'])
                reg = app.registration(self.lock,q,sim.stamp()['state'])
                sim.session,sim.chain = reg['session'],reg['chain']
                def deliver(packet):
                    raw = ask(packet)
                    seen.append(wire.parse_reply(raw,app.read_next_question(packet)))
                    return raw
                doc = api.run(self.base,reg,sim,deliver)
                self.assertEqual([k['value'] for k in doc['decisions']],list(fixture.STEPS[i]))
                self.assertEqual(sim.tick,[280,560,840,840][i])
                self.assertEqual(doc['arm'] is None,i<2)
        self.assertEqual(len(seen),7)

    def test_packet(self):
        q = wire.payload('User instruction',bytes(h.SIZE*2))
        self.assertEqual(app.read_next_question(q),h.question('User instruction',[h.sha(bytes(h.SIZE))]*2))
        with self.assertRaises(ValueError):
            app.read_next_question(q.replace(b'{',b'{"episode":1,'))

    def test_card_refuses(self):
        with self.assertRaises(ValueError):
            app.score(dict(plan=self.lock,records=[],digest=pin([])),pin(self.lock))
        alt = deepcopy(self.lock)
        alt['ids'] = []
        with self.assertRaises(ValueError):
            app.score(dict(plan=alt,records=[],digest=pin([])),pin(alt))

    def test_cli_once(self):
        root = self.base/'ledger'
        argv = [sys.executable,'-B','-I','-S',app.__file__,'freeze','--panel','selftest','--out',str(root)]
        self.assertEqual(subprocess.check_output(argv).decode().strip(),pin(self.lock))
        self.assertEqual(app.read(root/'plan.json'),self.lock)
        self.assertNotEqual(subprocess.run(argv,stderr=subprocess.PIPE,stdout=subprocess.PIPE).returncode,0)
        self.assertFalse((root/'spent.json').exists())

    def test_external_is_not_selftest(self):
        with self.assertRaises(ValueError):
            app.make_plan('transfer',pin(['test',app.SCHEMA]),pin('x'))
        with self.assertRaises(ValueError):
            app.make_plan('selftest',pin('participant'),pin('x'))


if __name__=='__main__':
    unittest.main()
