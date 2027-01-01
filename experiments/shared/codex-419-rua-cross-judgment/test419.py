"""Synthetic exhaustive signatures and native examples. No simulation."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import subprocess
import json
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check419 import x, app, digest, save, read


class Cross(unittest.TestCase):
    def test_all_exclusive_patterns(self):
        for axis,n in [('mover',2),('contacts',4)]:
            for r in product([None,*range(n)],repeat=n):
                info = x.audit_axis(axis,{'one':r})
                self.assertEqual(info['within']['hits'],len(set(r)-{None}))
                self.assertEqual(info['all_strict'],int(r==tuple(range(n))))
                self.assertEqual(info['strict']+info['other_only']+info['absent'],n)
                self.assertIsNone(info['leave_one_out'])
                self.assertEqual(info['within']['hits'],info['shared']['hits'])

    def test_no_leakage_from_held_out_slot(self):
        patterns = list(product([0,1,None],repeat=2))
        for a,b,c in product(patterns,repeat=3):
            info = x.audit_axis('order',{'a':a,'b':b,'c':c})
            # Select a mapping using only the first and second resets, never the third.
            count = lambda m:sum(val==m[k] for row in (a,b) for k,val in enumerate(row))
            chosen = [1,0] if count([1,0])>count([0,1]) else [0,1]
            held = info['rows'][2]['leave_one_out']
            self.assertEqual(held['mapping'],chosen)
            self.assertEqual(held['hits'],sum(val==chosen[k] for k,val in enumerate(c)))
            self.assertLessEqual(info['strict'],info['shared']['hits'])
            self.assertLessEqual(info['shared']['hits'],info['within']['hits'])

    def test_assignment_is_one_to_one(self):
        d = x.audit_axis('contacts',{'a':[1,1,1,1]})
        self.assertEqual((d['strict'],d['off_target'],d['other_only'],d['absent']),(1,3,0,3))
        d = x.audit_axis('contacts',{'a':[3,0,1,2]})
        self.assertEqual(d['mapping'],[1,2,3,0])
        self.assertEqual((d['strict'],d['other_only'],d['within']['hits']),(0,4,4))

    def test_disallow_malformed_or_combined(self):
        for v in ([1],[0,True],[0,2],[1,1,1],[-1,0],[1.,0]):
            with self.assertRaises(ValueError):
                x.matrix(v)
        for axis,v in [('mover',[0,1,2,3]),('contacts',[0,1]),('other',[0,1])]:
            with self.assertRaises(ValueError):
                x.audit_axis(axis,{'one':v})
        p = dict(actor='a',panel='pair',groups={'order':{'one':[0,1]}})
        for other in [p,dict(p,actor='b'),dict(p,panel='contacts')]:
            with self.assertRaises(ValueError):
                x.combine([p,other])

    def test_native_and_cli(self):
        with TemporaryDirectory() as tmp:
            for kind in ('pairs','contacts'):
                archive = ARCHIVE if kind=='pairs' else None
                cat = app.catalog(kind,archive)
                prefix,pin,seal = app.EXAMPLES[kind]
                plan = app.SHARED/(prefix+'.json')
                ev = app.contacts.ref.read(app.SHARED/(prefix+'.json.gz'))
                part = x.verified(cat,kind,read(plan),pin,ev,seal)
                file = Path(tmp)/(kind+'.json')
                save(file,ev)
                args = [sys.executable,'-B','-I','-S',str(Path(x.__file__)),
                        '--batch',str(plan),pin,str(file),seal]
                if archive:
                    args.extend(['--pairs-zip',str(archive)])
                self.assertEqual(json.loads(subprocess.check_output(args))['digest'],digest(x.combine([part])))
                bad = deepcopy(ev)
                bad['traces'][0]['states']='0'*64
                with self.assertRaises(ValueError):
                    x.verified(cat,kind,read(plan),pin,bad,digest(bad))


if __name__=='__main__':
    ARCHIVE=Path(sys.argv.pop(1))
    unittest.main()
