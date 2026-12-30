import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan309 import app, skill, wire, worker, pin, sha


class Named(unittest.TestCase):
    def setUp(self):
        self.rgb = bytes(skill.SIZE)+b'z'*skill.SIZE
        self.user = 'put the soap in the wooden tray and the milk in the basket'

    def packet(self,j=0):
        return wire.payload(app.api.prompt(self.user,skill.FIELDS[j]),self.rgb)

    def test_translation(self):
        for j,pair in enumerate(skill.ACTIONS):
            packet = self.packet(j)
            for k,name in enumerate((*pair,'INVALID')):
                seen = []
                def ask(line):
                    text,rgb,views = skill.unpack(line)
                    seen.append(skill.stage(text))
                    self.assertIn(self.user,text)
                    self.assertNotIn('boolean',text)
                    self.assertEqual(self.rgb,rgb)
                    self.assertEqual(skill.key(text,views),app.v1.read_next_question(line))
                    return wire.encode(dict(question=skill.key(text,views),answer=name))+b'\n'
                reply,log = skill.bridge(packet,ask)
                self.assertEqual(seen,[j])
                self.assertEqual(log['action'],name)
                self.assertEqual(log['reply'],sha(reply))
                self.assertEqual(wire.parse_reply(reply,app.v1.read_next_question(packet)),('false','true','INVALID')[k])

    def test_reject(self):
        packet = self.packet()
        for answer in ('tray','true',' retry',True,None):
            with self.assertRaises(ValueError):
                skill.bridge(packet,lambda raw:wire.encode(dict(question=app.v1.read_next_question(raw),answer=answer))+b'\n')
        with self.assertRaises(ValueError):
            skill.bridge(packet,lambda raw:wire.encode(dict(question=app.v1.read_next_question(packet),answer='wait'))+b'\n')
        for bad in (packet[:-1],packet.replace(b'User:',b'Goal:'),packet.replace(b'User:',b'User: hidden'),
                    b'{"state":0,'+packet[1:],packet.replace(b'"rgb":',b'"rgb":"a","rgb":')):
            with self.assertRaises(ValueError):
                skill.bridge(bad,lambda raw:self.fail('forwarded'))

    def test_gate(self):
        controls = []
        for k in range(4):
            msg = worker.probe(k)
            text,_,views = skill.unpack(msg)
            controls.append(dict(question=skill.key(text,views),prompt=sha(text.encode()),packet=sha(msg[:-1]),
                stage=k//2,token_digest=pin(k),input_tokens=100,logits=[1.,0.][::1-2*(k%2)],
                action=worker.WORDS[k],local_ns=2))
        checks = controls+copy.deepcopy(controls)
        good = worker.gate(checks)
        checks[-1]['local_ns']+=1
        self.assertEqual(worker.gate(checks)['anchor'],good['anchor'])
        checks[-1]['logits'][1]+=1
        with self.assertRaises(ValueError):
            worker.gate(checks)
        self.assertEqual(worker.choose(1,[1.,1.]),'INVALID')
        for logits in ([1.,float('inf')],[float('nan'),2.],[1.,False],[0.,1.,2.]):
            with self.assertRaises(ValueError):
                worker.choose(1,logits)

    def test_returns(self):
        doc = app.v1.read(app.HERE/'selftest.json')
        rows = doc['records']
        z = skill.handbacks(rows)
        self.assertEqual((z['issued'],z['returned_on_tick'],z['unissued_after_invalid']),(9,9,3))
        self.assertEqual(z['by_boundary'],[4,3,2])
        for key,value in (('tick',281),('session','foreign'),('owner','other'),('sim_us',0)):
            bad = copy.deepcopy(rows)
            bad[0]['receipt']['returns'][0]['end'][key] = value
            with self.assertRaises(ValueError):
                skill.handbacks(bad)
        rows[-1]['receipt']['returns'].pop()
        with self.assertRaises(ValueError):
            skill.handbacks(rows)


if __name__=='__main__':
    unittest.main()
