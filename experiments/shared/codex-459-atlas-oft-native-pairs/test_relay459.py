"""In-memory, disconnected duplex transport; no real registration, grant, calls or images."""
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import relay459 as relay
from relay459 import wire as w, pin, sha
import test459 as fixtures


class Memory:
    def __init__(self):
        self.db = {}

    def claim(self,key,owner,offset,blob):
        if key in self.db:
            raise ValueError('duplicate')
        self.db[key] = [owner,offset,sha(blob)]
        return lambda raw:self.db[key].append(sha(raw))


class RelayTest(unittest.TestCase):
    def setUp(self):
        self.x = fixtures.Transport()
        self.x.setUp()
        self.db,self.inbox,self.keys = Memory(),[],[]
        self.server = self.link()

    def link(self):
        x = self.x
        with patch.object(w,'PLAN',pin(x.plan)):
            return relay.Relay(x.plan,0,x.record,x.actual,x.handshake,self.db,lambda:None,self.on_request,self.on_reply)

    def on_request(self,blob):
        key = list(self.db.db)[-1]
        # The simulator side and the independent relay must derive the same key.
        if self.keys:
            self.assertEqual(key,self.keys[-1])
        self.assertEqual(self.db.db[key][-1],sha(blob))
        self.assertEqual(len(self.db.db[key]),3)
        return self.x.fake(key,blob)

    def on_reply(self,raw):
        self.assertEqual(self.db.db[list(self.db.db)[-1]][3],sha(raw))
        self.inbox.append(raw)

    def exchange(self,key,blob):
        self.keys.append(key)
        self.server.step(BytesIO(blob))
        self.assertEqual(len(self.inbox),1)
        return self.inbox.pop()

    def complete(self):
        client = self.x.open()
        client.exchange_once = self.exchange
        client.reset()
        tape = []
        for i in range(w.N//w.H):
            block,_ = client.predict(fixtures.packet(i))
            client.queue.extend(block)
            for _ in range(w.H):
                tape.append(client.queue.popleft().copy())
        return client.finish(w.np.stack(tape))

    def test_disconnected_round_trip(self):
        actual = self.complete()
        result = self.server.close(actual)
        self.assertEqual(len(self.db.db),71)
        self.assertEqual([s['offset'] for s in result['exchanges']],[None,*range(0,560,8)])
        self.assertEqual([r['key'] for r in result['exchanges']], self.keys)
        self.assertRaises(ValueError,self.server.close,actual)
        self.assertRaises(ValueError,self.server.step,BytesIO(w.RESET))

    def test_reordered_packets_fail(self):
        actual = self.complete()
        actual['packets'].reverse()
        self.assertRaisesRegex(ValueError,'disagree',self.server.close,actual)

    def test_new_link_cannot_retry_failed_send(self):
        def unknown(b):
            raise TimeoutError
        self.server.request = unknown
        self.assertRaises(TimeoutError,self.server.step,BytesIO(w.RESET))
        self.assertEqual(len(self.db.db),1)
        self.assertRaises(ValueError,self.server.step,BytesIO(w.RESET))
        self.assertRaisesRegex(ValueError,'duplicate',self.link().step,BytesIO(w.RESET))
        self.assertEqual(self.x.fake.sent,[])

    def test_partial_delivery_preserves_receipt(self):
        def disconnected(b):
            raise BrokenPipeError
        self.server.deliver = disconnected
        self.assertRaises(BrokenPipeError,self.server.step,BytesIO(w.RESET))
        self.assertEqual(next(iter(self.db.db.values()))[-1],sha(w.ACK))
        self.assertRaises(ValueError,self.server.close,{})
        self.assertRaises(ValueError,self.link().step,BytesIO(w.RESET))

    def test_rejection_before_first_prediction(self):
        spec = w.check_handshake(self.x.handshake,self.x.actor)
        base = w.encode(fixtures.packet(0),spec)
        for blob in (w.RESET,base[:-1],base.replace(b'place test',b'other test'),
                     base[:-1]+b'\1', base.replace(b'"state":',b'"task_id": 0, "state":')):
            self.db,self.x.fake = Memory(),fixtures.Fake()
            link = self.link()
            link.step(BytesIO(w.RESET))
            self.assertRaises(ValueError,link.step,BytesIO(blob))
            self.assertEqual(len(self.x.fake.sent),1)

    def test_changed_output_tape_not_just_first_image(self):
        actual = self.complete()
        actual['actions'] = '1'*64
        self.assertRaisesRegex(ValueError,'disagree',self.server.close,actual)

    def test_lost_authority_after_claim(self):
        calls = []
        def guard():
            calls.append(1)
            if len(calls)==2:
                raise PermissionError
        self.server.guard = guard
        self.assertRaises(PermissionError,self.server.step,BytesIO(w.RESET))
        self.assertEqual(len(self.db.db),1)
        self.assertFalse(self.inbox or self.x.fake.sent)
        self.assertRaises(ValueError,self.link().step,BytesIO(w.RESET))

    def test_wrong_reply_is_retained_but_not_delivered(self):
        self.server.request = lambda data:b'{"reset": false}\n'
        self.assertRaisesRegex(ValueError,'not acknowledged',self.server.step,BytesIO(w.RESET))
        self.assertEqual(len(next(iter(self.db.db.values()))),4)
        self.assertFalse(self.inbox)
        self.assertRaises(ValueError,self.link().step,BytesIO(w.RESET))

    def test_private_journal_is_exclusive(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root,prior = base/'one',base/'prior'
            root.mkdir();prior.mkdir()
            j = relay.Journal(root,[prior])
            key,owner = '3'*64,'4'*64
            finish = j.claim(key,owner,None,w.RESET)
            self.assertRaises(ValueError,j.claim,key,owner,None,w.RESET)
            self.assertEqual((root/key/'request').read_bytes(),w.RESET)
            self.assertTrue((root/key/'spent').is_file())
            finish(w.ACK)
            self.assertRaises(FileExistsError,finish,w.ACK)
            (prior/owner).mkdir()
            self.assertRaises(ValueError,j.claim,owner,key,None,w.RESET)
            (prior/'STOP').touch()
            self.assertRaises(ValueError,j.claim,'9'*64,owner,None,w.RESET)


if __name__=='__main__':
    unittest.main()
