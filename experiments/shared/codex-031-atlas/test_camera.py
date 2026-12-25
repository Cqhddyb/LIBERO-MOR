import copy
import unittest
from linux_camera import gpu_check, VIEWS


class CameraTests(unittest.TestCase):
    def test_pairs(self):
        b=dict(trace='a'*64,end='b'*64)
        a=dict(**b,passed=True,rgb=dict(zip(VIEWS,['1'*64,'2'*64])),pixels=[86,86,86,86,0],samples=0)
        self.assertEqual(gpu_check(b,[a,a]),[])
        c=copy.deepcopy(a);c['pixels'][3]=85
        self.assertEqual(gpu_check(b,[a,c]),['image_mismatch','pixels'])
        d=dict(a,end='c'*64)
        self.assertEqual(gpu_check(b,[d,d]),['cpu_mismatch'])
        with self.assertRaises(ValueError):gpu_check(b,[a,dict(a,raw='private')])

    def test_pci_binding(self):
        from vla_diag_atlas_device import unique_egl
        self.assertEqual(unique_egl({4:0},'00000000:DA:00.0','0000:da:00.0'),4)
        for mapping in [{},{1:1},{0:0,1:0}]:
            with self.assertRaises(RuntimeError):unique_egl(mapping,'0000:01:00.0','0000:01:00.0')
        with self.assertRaises(RuntimeError):unique_egl({1:0},'0000:01:00.0','0000:01:00.1')
