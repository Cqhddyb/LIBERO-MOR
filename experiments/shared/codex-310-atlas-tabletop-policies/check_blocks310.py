"""Exercise admission, spent markers and two prior pilots without a GPU or simulator."""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Box
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import continue310 as host
from continue310 import r, blocks as b, save, pin, read
import test_blocks310 as fixtures


class Entry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = fixtures.fixtures()[0]
        cls.pilots = {part:b.read(b.HERE/(part+'.json.gz')) for part in b.PILOT}

    def test_all_prior_receipts_and_profile(self):
        data = deepcopy(r.locked())
        with TemporaryDirectory() as tmp,patch.object(host,'HERE',Path(tmp)),patch.object(host.pilot,'HERE',Path(tmp)),\
                patch.object(host.pilot,'locked',return_value=data),patch.object(r,'locked',return_value=data):
            root = Path(tmp).resolve()
            allrows = {}
            for m in r.BLOCKS:
                folder = root/m
                folder.mkdir()
                data['profiles'][m]['profile'] = pin(m)
                allrows[m] = []
                for part,key,grant,rows in [('','first',r.assignment(m),self.pilots['first'][m]),
                        ('pilot_tail','tail',host.pilot.assignment(m),self.pilots['pilot_tail'][m]),
                        ('group0','group0',b.assignment(m,0,[]),self.samples[m])]:
                    work = folder/part
                    if part:
                        work.mkdir()
                    (root/f'spent-{key}-{m}').mkdir()
                    save(root/f'grant-{key}-{m}.json',grant)
                    save(work/'assigned.json',grant)
                    save(work/'synthetic.json',m)
                    save(work/'receipts.json',rows)
                    save(work/'complete.json',pin(rows))
                    allrows[m].extend(rows)
            with patch.object(r,'inspect',lambda folder,m,i:allrows[m][i]):
                self.assertEqual(host.predecessors(root,0),[])
                self.assertEqual(host.predecessors(root,1),[pin(self.samples)])
                allrows['tbd'][2] = allrows['tbd'][3]
                self.assertRaisesRegex(ValueError,'unsealed',host.predecessors,root,1)

    def test_uncertain_marks_are_terminal(self):
        with TemporaryDirectory() as tmp,patch.object(host,'HERE',Path(tmp)),patch.object(host,'predecessors',return_value=[]):
            root = Path(tmp).resolve()
            m = 'tbd'
            (root/m).mkdir()
            item = b.assignment(m,0,[])
            save(root/f'grant-group0-{m}.json',item)
            self.assertRaisesRegex(ValueError,'registered release',host.authorize,root,m,0,pin(r.assignment(m)))
            self.assertEqual(host.authorize(root,m,0,pin(item)),item)
            (root/m/b.audit.tag(m,87)['key']).mkdir()
            self.assertRaisesRegex(ValueError,'already known',host.authorize,root,m,0,pin(item))

    def test_no_automatic_next_block(self):
        for stop in (True,False):
            for m in r.BLOCKS:
                data = deepcopy(r.locked())
                data['profiles'][m]['profile'] = pin(m)
                client = Box(spec={'native_replan_horizon':r.BLOCKS[m]})
                port = r.native.gate if m=='molmo' else r.native.second
                calls = []
                def issue(folder,model,i,c,egl,gpu):
                    self.assertEqual((folder,model,c,egl,gpu),(root/m,m,client,1,7))
                    calls.append(i)
                    if stop:
                        (root/'STOP').touch()
                    return self.samples[m][i-8]
                with TemporaryDirectory() as tmp,patch.object(host,'HERE',Path(tmp)),\
                        patch.object(host,'predecessors',return_value=[]),patch.object(r,'locked',return_value=data),\
                        patch.object(r.native,'hardware',return_value=r.DEVICE),patch.object(port,'profile',return_value=m),\
                        patch.object(r.native.g,'configure',return_value=r.native.g.prior()['stack']),\
                        patch.object(r.native.g.p,'verify_assets',return_value=r.native.first.ASSETS),\
                        patch.object(r,'exclusive_device',return_value=nullcontext(1)),\
                        patch.object(r.sim,'policy_worker',return_value=nullcontext(client)),\
                        patch.object(r,'issue',issue),patch('builtins.print'):
                    root = Path(tmp).resolve()
                    (root/m).mkdir()
                    permit = b.assignment(m,0,[])
                    save(root/f'grant-group0-{m}.json',permit)
                    args = Box(run=root,policy=m,release=pin(permit),block=0,gpu=7,worker_python=None,dependencies=None)
                    if stop:
                        self.assertRaisesRegex(ValueError,'stop requested',host.run,args)
                        self.assertEqual(calls,[8])
                        self.assertFalse((root/m/'group0/complete.json').exists())
                    else:
                        host.run(args)
                        self.assertEqual(calls,list(range(8,88)))
                        self.assertEqual(read(root/m/'group0/complete.json'),pin(self.samples[m]))
                    self.assertRaisesRegex(ValueError,'uncertain',host.run,args)


if __name__=='__main__':
    unittest.main()
