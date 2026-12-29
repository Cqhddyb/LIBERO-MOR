from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import frames286 as f


def mock():
    items,data = [],{}
    for i in (0,1):
        pair = (bytes([i])*f.frames.SIZE,bytes([7])*f.frames.SIZE)
        rgb = list(map(f.sha,pair))
        key = f.frames.frame_id(rgb)
        items.append(dict(slot=0,scene='test',seed=42,layout=i,source=f.pin([i]),reset=f.pin(i),rgb=rgb,image=key))
        data[key] = pair
    return dict(phase='dev',origin=f.pin('test'),frames=items),data


class TestFrames(unittest.TestCase):
    def test_plans(self):
        plans = f.plans()
        self.assertEqual([len(plans[k]['frames']) for k in ('dev','transfer')],[8,292])
        self.assertEqual(len({r['image'] for plan in plans.values() for r in plan['frames']}),300)

    def test_repeated(self):
        spec,store = mock()
        with TemporaryDirectory() as temp:
            log = []
            def get(r):
                log.append(r['image'])
                return store[r['image']]
            path = Path(temp)/'pair.zip'
            f.frames.pack(spec['frames'],get,path)
            rec = f.verify(spec,path)
            self.assertEqual(log,list(store))
            self.assertEqual(rec['raw_bytes'],4*f.frames.SIZE)
            a = rec['trials']
            for k in ('0','1'):
                self.assertEqual(a['reset'+k]['wrong_pair'],0)
                self.assertEqual(a['seed'+k]['wrong_front'],8)
                self.assertEqual(a['seed'+k]['wrong_wrist'],0)
            self.assertNotEqual(a['seed0']['delivery_digest'],a['seed1']['delivery_digest'])
            self.assertRaises(FileExistsError,f.frames.pack,spec['frames'],get,path)

    def test_bindings(self):
        items = mock()[0]['frames']
        for k in ('image','reset','source','layout'):
            bad = deepcopy(items)
            bad[0][k] = bad[1][k]
            self.assertRaises(ValueError,f.frames.validate,bad)
        self.assertRaises(ValueError,f.frames.validate,items[:1])

    def test_role_or_camera_swap(self):
        spec,store = mock()
        with TemporaryDirectory() as temp:
            def get(r):
                return store[r['image']][::-1]
            self.assertRaises(ValueError,f.frames.pack,spec['frames'],get,Path(temp)/'wrong.zip')
            raw = {k:b''.join(v) for k,v in store.items()}
            keys = list(raw)
            raw[keys[1]] = raw[keys[0]]
            self.assertRaises(ValueError,f.frames.replay,spec['frames'],raw,0)


if __name__=='__main__':
    unittest.main()
