"""Run from an extracted camera kit. Recounting needs only the standard library."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def verify(root, synthetic):
    checks = json.loads((root/'checksums.json').read_bytes())
    for file,digest in checks.items():
        path = (root/file).resolve(strict=True)
        if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('different file: '+file)
    print('verified files:',len(checks))
    shared = root/'experiments/shared'
    d = shared/'codex-248-rua-camera-conformance'
    sys.path[:0] = [str(d),str(root)]
    import counter248 as c
    if c.pin(c.trusted.roster()[0])!='371f1468746bedf75c850c6a72d12d06c08725d90e13b0b0aeb89bd15201ac9e':
        raise ValueError('different route or observation contract')
    for part in ('pilot','transfer'):
        ref = c.read(c.PREVIOUS/(part+'-card.json'))
        value = c.measure(part)
        if c.pin(value)!=c.pin(c.read(d/(part+'.json'))):
            raise ValueError('different control')
        print(part,'paired timings:',ref['overall'])
        print(part,'hypothetical wrong cache only:',value['totals'])
    if synthetic:
        import unittest
        from scripts.vla_diag_rua_deadline import CommandWindow
        from scripts.vla_diag_rua_camera_check import check_factory, RoleFrames, Frames
        print('Host API:',CommandWindow.__name__)
        print(check_factory(Frames,'separate'))
        print(check_factory(RoleFrames,'fanout'))
        tests = unittest.defaultTestLoader.discover(str(d),pattern='test_conformance.py')
        if tests.countTestCases()!=7 or not unittest.TextTestRunner().run(tests).wasSuccessful():
            raise ValueError('adapter test failure')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--synthetic',action='store_true',help='also run generated camera tests with NumPy')
    verify(Path(__file__).resolve().parent,ap.parse_args().synthetic)
