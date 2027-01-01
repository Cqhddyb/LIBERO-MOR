"""Private-write behavior against a toy identity and in-memory peer, never a real worker."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import commission455 as c


class Spent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = c.design()
        cls.template = deepcopy(cls.original)
        cls.template['profile']['actor'] = dict(policy='fake',adapter='fixture',reset_seed=0)
        cls.template['keys'] = [c.digest(['toy',i]) for i in range(35)]
        cls.template['plan'],cls.answers = c.motor.demo(8)
        cls.template['pin'] = cls.answers['pin']

    def setUp(self):
        self.spec = deepcopy(self.template)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.pin = c.digest(self.spec)
        for fake in (patch.object(c,'design',return_value=self.template),patch.object(c.ext,'INTERFACE',{'test':True})):
            fake.start()
            self.addCleanup(fake.stop)
        self.hello = b'{"interface": {"test": true}, "file_sha256": "fixture"}\n'
        self.sent = 0

    def send(self,msg):
        if msg==c.RESET:
            self.assertEqual((self.root/c.service_id(self.spec)/'reset.spent').read_bytes(),msg)
            return b'{"reset": true}\n'
        answer = self.answers['blocks'][self.sent]
        folder = self.root/self.spec['keys'][self.sent]
        self.assertEqual((folder/'request.spent').read_bytes(),msg)
        self.assertEqual(c.sha(msg),answer['packet'])
        self.sent += 1
        return json.dumps(dict(chunk=answer['chunk'],ms=1.25)).encode()+b'\n'

    def deliver(self,tx):
        return c.exchange_once(self.root,self.spec,self.pin,self.hello,lambda:None,tx)

    def test_complete_then_read_only(self):
        c.reserve(self.root,self.spec,self.pin)
        self.assertEqual(self.deliver(self.send),self.answers)
        self.assertEqual(c.inspect(self.root,self.spec,self.pin),self.answers)
        self.assertRaises(ValueError,c.reserve,self.root,self.spec,self.pin)
        self.assertRaises(ValueError,self.deliver,self.send)
        self.assertEqual(self.sent,35)
        (self.root/self.spec['keys'][-1]/'request.spent').write_bytes(b'changed')
        self.assertRaises(ValueError,c.inspect,self.root,self.spec,self.pin)

    def test_interrupted_spent(self):
        c.reserve(self.root,self.spec,self.pin)
        def fail(msg):
            if msg!=c.RESET:
                raise TimeoutError('no ack')
            return self.send(msg)
        self.assertRaises(TimeoutError,self.deliver,fail)
        self.assertTrue((self.root/self.spec['keys'][0]/'request.spent').exists())
        self.assertFalse((self.root/self.spec['keys'][1]).exists())
        self.assertRaises(ValueError,self.deliver,self.send)
        self.assertRaises(ValueError,c.outstanding,self.root,self.spec)

    def test_stopped(self):
        (self.root/'STOP').touch()
        self.assertRaises(ValueError,c.reserve,self.root,self.spec,self.pin)

    def test_old_late_packet_prevents_start(self):
        (self.root/self.spec['keys'][-1]).mkdir()
        self.assertRaises(ValueError,c.reserve,self.root,self.spec,self.pin)
        self.assertFalse((self.root/c.service_id(self.spec)).exists())

    def test_bad_release_or_worker(self):
        self.assertRaises(ValueError,c.reserve,self.root,self.spec,'0'*64)
        self.assertRaises(ValueError,c.check_service,self.spec,self.hello.replace(b'fixture',b'other'))
        self.spec['profile']['device'] = 'cpu'
        self.assertRaises(ValueError,c.reserve,self.root,self.spec,c.digest(self.spec))

    def test_bad_first_reply_stops(self):
        c.reserve(self.root,self.spec,self.pin)
        def malformed(msg):
            return self.send(msg) if msg==c.RESET else b'{"ms": 1, "chunk": []}\n'
        self.assertRaises(ValueError,self.deliver,malformed)
        self.assertTrue((self.root/self.spec['keys'][0]/'reply').exists())
        self.assertFalse((self.root/self.spec['keys'][1]).exists())


if __name__=='__main__':
    unittest.main()
