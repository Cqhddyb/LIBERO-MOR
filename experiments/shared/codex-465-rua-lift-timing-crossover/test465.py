"""Synthetic authority and in-memory wire tests. No simulator, children, private data or model."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import calibration465 as c
from calibration465 import H,N,AT,ARMS,match,instrument,sha,pin
import pipes465 as pipes
import test_matched464 as toy


def artificial(i):
    return b''.join(struct.pack('<7f', .125*(i+1),t/512,-.25,-0.,.5,.625,1.) for t in range(N))


def fixture(i):
    f = toy.Fixture(reports=False,text='toy'+str(i))
    def exchange(k):
        d = instrument.intervention(i,k)
        lib = {f.text:instrument.truncate(artificial(i),d)}
        def answer(data,cut):
            assert sha(data[16:])==list(f.log.items.values())[-1][2]
            return instrument.reply(data,k,lib)
        return answer
    f.workers = {k:pipes.bind(f.reg,k,f.worlds,exchange(k)) for k in match.ROLES}
    return f


class Tests(unittest.TestCase):
    def test_balance_and_byte_position(self):
        for i in range(4):
            d = c.describe(artificial(i))
            self.assertEqual(c.variant(i,'brain'),('short','long','long','short')[i])
            for k in match.ROLES:
                tape = instrument.truncate(artificial(i),instrument.intervention(i,k))
                self.assertEqual(sha(tape),d['variants'][c.variant(i,k)]['commands'])
                self.assertEqual(tape[AT*28:(AT+1)*28],bytes(24)+struct.pack('<f',1.))

    def test_four_arms_one_interruption(self):
        for i in range(4):
            f = fixture(i)
            trace = f.run()
            summary = c.describe(artificial(i))
            audit = match.audit(f.reg,trace)
            self.assertEqual((audit['first_writer_tick'],audit['first_action_tick']),(120,121))
            self.assertEqual(len(pipes.check_calls(f.reg,i,summary,trace)),108)
            self.assertEqual(len(f.log.items),113)
            self.assertTrue(all(len(x)==4 for x in f.log.items.values()))
            for name,world in f.worlds.items():
                self.assertEqual(len(world.reads),70)
                self.assertEqual(sha(world.tape),summary['variants'][c.variant(i,name)]['commands'])
            self.assertRaises(ValueError, f.run)

    def test_altered_even_if_unchosen(self):
        f = fixture(0)
        trace = f.run()
        summary = c.describe(artificial(0))
        for field,bad in [('block',pin('wrong')),('key',pin('new clock')),('choice',False),('model_ns',None)]:
            rec = deepcopy(trace)
            rec['rounds'][-1]['calls'][0][field] = bad
            self.assertRaises(ValueError,pipes.check_calls,f.reg,0,summary,rec)
        self.assertRaises(ValueError,pipes.check_calls,f.reg,1,summary,trace)

    def test_invalid_frames(self):
        state = struct.pack('<9f',0,0,0,0,0,0,1,0,0)
        msg = bytes(16)+struct.pack('<II',120,1)+b'x'+bytes(instrument.PIXELS)+state
        lib = {'x':artificial(0)}
        for raw in (msg[1:],msg[:-1],msg+b'?',msg[:16]+bytes([121])+msg[17:],msg[:-36]+bytes(36),
                    msg[:24]+b'y'+msg[25:]):
            self.assertRaises(ValueError,instrument.reply,raw,'brain',lib)

    def test_grip_and_duration(self):
        for count in (True,0,2,7,9):
            self.assertRaises(ValueError,instrument.truncate,artificial(0),count)
        b = bytearray(artificial(1))
        b[28*AT+24]^=1
        self.assertRaises(ValueError,instrument.truncate,bytes(b),1)
        self.assertRaises(ValueError,c.describe,bytes(b))

    def test_key_order_not_serialization_order(self):
        import json
        jobs = [match.register(pin(i),pin('screen'),'toy',pin('a'),pin('b'),reports=False) for i in range(4)]
        plan = dict(start=pin('synthetic'),jobs=jobs)
        self.assertEqual(c.static(plan),c.static(json.loads(c.encode(plan))))
        self.assertEqual(len(c.static(plan)),61)

    def test_unshared_state(self):
        f = fixture(1)
        f.fault = 'changed'
        self.assertRaises(ValueError,f.run)
        self.assertEqual(len(f.log.items),5)


if __name__=='__main__':
    unittest.main()
