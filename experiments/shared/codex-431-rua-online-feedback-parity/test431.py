"""Offline negative controls only; no adapter or environment is executed."""
from pathlib import Path
from copy import deepcopy
import sys
import struct
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired431 as p


class Parity(unittest.TestCase):
    def test_groups(self):
        plan = p.read(p.HERE/'plan.json')
        keys = []
        for phase,pair in p.PHASES.items():
            group = plan['batches'][phase]
            order = list(p.ARMS)
            if phase=='rest':
                order.reverse()
            self.assertEqual([(r['arm'],r['job']['pair'],r['job']['side']) for r in group],
                             [(a,pair,j) for a in order for j in (0,1)])
            keys.extend(r['job']['key'] for r in group)
        self.assertEqual(len(set(keys)),16)

    def test_ipc_delta(self):
        image = bytes(256*256*3)
        packets, rows = [], []
        for i in range(9):
            state = struct.pack('<9f', 0.028 if i==8 else .01, 0,0,0,0,0,1,0,0)
            packet = b'\1\0\0\0x' + image*2 + state
            packets.append(packet)
            rows.append(dict(front=p.sha(image),wrist=p.sha(image),packet=p.sha(packet),state=p.sha(state),writer='direct'))
        self.assertEqual(p.feedback(rows,packets,'x'),18000)
        self.assertIsNone(p.feedback(rows[:-1],packets[:-1],'x'))
        packets[6] = packets[8]
        with self.assertRaisesRegex(ValueError,'mixed'):
            p.feedback(rows,packets,'x')

    def test_threshold_and_block(self):
        table = p.read(p.base.HERE/'design.json')['config']['heads']
        head = next(iter(table))
        for arm in p.ARMS:
            for dx in [-10_000,-9999,9999,10_000]:
                retry = abs(dx)<10_000
                path = arm.split('_')[1]+('_retry' if retry else '_keep')
                rows = [dict(writer='skill' if arm.startswith('hybrid') and i<(8 if retry else 10) else 'direct',
                             selected=block,count=20) for i,block in enumerate(table[head][path]['blocks'])]
                self.assertIs(p.validate_path(arm,rows,head,dx),retry)
                with self.assertRaises(ValueError):
                    p.validate_path(arm,rows,head,None)
                rows[6]['selected'] = p.sha(b'wrong')
                with self.assertRaisesRegex(ValueError,'writer'):
                    p.validate_path(arm,rows,head,dx)

    def test_holds(self):
        a = dict(head='h',trace=dict(rows=[dict(packet='a',frame=0,first=0,count=20,selected='b')]),
                 motion=dict(commands='x',signals=[],states='s',raw='r'))
        b = deepcopy(a)
        b['trace']['rows'][0].update(first=1,count=19)
        b['motion']['commands'] = 'y'
        self.assertEqual(p.compare(a,b)['first_schedule_difference'],dict(reason='hold',tick=1))
        b['trace'] = a['trace']
        with self.assertRaisesRegex(ValueError,'command path'):
            p.compare(a,b)

    def test_missing(self):
        with self.assertRaisesRegex(ValueError,'incomplete'):
            p.summarize([dict(pair='a',arm='direct_clean',side=0,key='x')]*8)


if __name__=='__main__':
    unittest.main()
