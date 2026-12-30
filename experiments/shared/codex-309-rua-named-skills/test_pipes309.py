"""Run the actual multiprocessing wait/relay with full-size synthetic packets, no simulator or policy."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read309 import host309,app,wire,skill,order,pin
import run300


class HostPipes(unittest.TestCase):
    def test_original_plan_only_unissued(self):
        auth = order('dev')
        orig = host309.interruption()['original']
        self.assertEqual(auth['plan'],orig['plan'])
        self.assertEqual(auth['unissued'],list(range(4,16)))
        self.assertNotEqual(pin(auth),pin(orig))
        self.assertEqual(pin(auth['plan']),'67cde76f61474c85b536d056f3a82dcc63bbd071f73d64353290a4b57f8da2bf')

    def test_real_pipes(self):
        ctx = host309.mp.get_context('spawn')
        seen = set()
        user = 'put the soap in the wooden tray and the milk in the basket'
        def submit(i,pipe):
            ask = run300.relay(pipe)
            for j,field in enumerate(skill.FIELDS):
                images = bytes([i])*skill.SIZE+bytes([240+j])*skill.SIZE
                packet = wire.payload(app.api.prompt(user,field),images)
                answer = wire.parse_reply(ask(packet),app.v1.read_next_question(packet))
                self.assertEqual(answer,('false','true')[(i>>j)%2])
            pipe.send_bytes(b'')
            return i
        def deliver(i,packet):
            def choose(line):
                text,rgb,views = skill.unpack(line)
                self.assertEqual(rgb[0],i)
                j = skill.stage(text)
                action = skill.ACTIONS[j][(i>>j)%2]
                return wire.encode(dict(question=skill.key(text,views),answer=action))+b'\n'
            return skill.bridge(packet,choose)[0]
        with ThreadPoolExecutor(max_workers=8) as pool:
            for ids in (list(range(4,8)),list(range(16,24))):
                host309.dispatch(ids,ctx,pool,submit,run300.bridge,deliver,seen)
        self.assertEqual(seen,{(i,j) for i in [4,5,6,7,*range(16,24)] for j in (0,1)})


if __name__=='__main__':
    unittest.main()
