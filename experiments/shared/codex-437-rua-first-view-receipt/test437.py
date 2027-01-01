"""No camera or simulation. Partial reads, malformed views, cross-session swaps and closed failure paths."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture437 import gate,digest,sha


class Image:
    shape = (256,256,3)
    dtype = 'uint8'
    def __init__(self,marker):
        self.data = bytes([marker]) * (256*256*3)
    def tobytes(self):
        return self.data


class Reader:
    def __init__(self,mode):
        self.mode = mode
        self.expected = dict(start={'end':'7'*64,'unused':'private string'},mask='0'*64,pixels=[8,5,1],
                             rgb={k:sha(Image(i).data) for i,k in enumerate(gate.CAMERAS)})
        self.screen = dict(start=self.expected['start'],rgb={})
        self.calls = 0

    def freeze(self,data,frame):
        if self.mode=='no_scene':
            raise ValueError('private freeze failure')

    def read(self,frame):
        self.calls+=1
        if self.mode=='empty':
            raise ValueError('private sensor exception')
        self.screen = deepcopy(self.expected)
        if self.mode=='partial':
            del self.screen['rgb'][gate.CAMERAS[1]]
            raise ValueError('private sensor exception')
        if self.mode=='corrupt':
            self.screen['pixels'] = [False,1,2]
        if self.mode=='changed':
            self.screen['mask'] = '1'*64
        if self.mode=='extra':
            self.screen['secret'] = 'private'
        if self.mode=='missing':
            return [Image(0)]
        if self.mode=='swap':
            return [Image(1),Image(0)]
        return [Image(0),Image(1)]


class Gate(unittest.TestCase):
    def setup_case(self,mode):
        self.v = Reader(mode)
        self.trial = digest(['artificial',mode])
        self.ref = digest(self.v.expected)
        self.g = gate.WitnessedViews(self.v,self.trial,self.ref)

    def failed(self,mode):
        self.setup_case(mode)
        with self.assertRaises(ValueError):
            self.g.freeze(None,0)
            self.g.read(0)
        rec = self.g.receipt
        summary = gate.verify(rec,self.trial,self.ref,digest(rec))
        self.assertFalse(summary['admitted'])
        self.assertNotIn('private',gate.canonical(rec))
        with self.assertRaises(ValueError): self.g.freeze(None,0)
        with self.assertRaises(ValueError): self.g.read(0)
        with self.assertRaises(ValueError): self.g.freeze(None,20)
        self.assertEqual(self.v.calls,int(mode!='no_scene'))
        return summary

    def test_partial(self):
        r = self.failed('partial')
        self.assertEqual(r['missing'],['wrist'])
        self.assertFalse(r['different'])

    def test_before_first_rgb(self):
        self.assertEqual(len(self.failed('empty')['missing']),4)

    def test_no_scene(self):
        self.assertEqual(self.failed('no_scene')['stage'],'freeze_failed')

    def test_invalid_count(self):
        self.assertEqual(self.failed('corrupt')['invalid'],['visibility'])

    def test_stale_images(self):
        self.assertEqual(self.failed('swap')['payload_error'],['front','wrist'])

    def test_short_payload(self):
        self.assertEqual(len(self.failed('missing')['payload_error']),2)

    def test_extra(self):
        self.failed('extra')

    def test_inner_does_not_check(self):
        self.assertEqual(self.failed('changed')['different'],['segmentation'])

    def test_route(self):
        self.setup_case('ok')
        with self.assertRaises(ValueError): self.g.freeze(None,3)
        self.g.freeze(None,0)
        self.g.read(0)
        original = self.g.receipt
        self.assertTrue(original['admitted'])
        with self.assertRaises(ValueError): self.g.read(0)
        with self.assertRaises(ValueError): self.g.freeze(None,0)
        self.g.freeze(None,4)
        self.g.read(4)
        self.assertEqual(self.g.receipt,original)
        self.assertEqual(self.v.calls,2)

    def test_identity(self):
        self.failed('partial')
        rec = self.g.receipt
        for i in range(3):
            args = [self.trial,self.ref,digest(rec)]
            args[i] = '9'*64
            with self.assertRaises(ValueError): gate.verify(rec,*args)
        rec['admitted']=True
        self.assertFalse(self.g.receipt['admitted'])
        with self.assertRaises(ValueError): gate.verify(rec,self.trial,self.ref,digest(rec))
        del rec['missing']
        with self.assertRaises(ValueError): gate.verify(rec,self.trial,self.ref,digest(rec))


if __name__=='__main__':
    unittest.main()
