"""No GPU, policy, simulator or real command dispatch. Verify grant boundaries and host reuse."""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Box
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pilot310 as p
from pilot310 import r, pin, read, save
import checks310 as fixtures


class Pilot(unittest.TestCase):
    def test_registration(self):
        keys = set()
        for name in r.BLOCKS:
            permit = p.assignment(name)
            self.assertEqual(permit['previous'],p.FIRST)
            self.assertEqual([t['index'] for t in permit['tickets']],list(range(2,8)))
            self.assertNotEqual(pin(permit),pin(r.assignment(name)))
            keys.update(t['key'] for t in permit['tickets'])
        self.assertEqual(len(keys),12)
        self.assertRaises(ValueError,p.assignment,'other')

    def test_predecessor(self):
        original = read(p.HERE/'first.json.gz')
        self.assertEqual(r.audit.paired('first',original)['ledger'],p.FIRST)
        data = deepcopy(r.locked())
        with TemporaryDirectory() as tmp, patch.object(p,'HERE',Path(tmp)),patch.object(p,'locked',return_value=data):
            base = Path(tmp).resolve()
            for name in r.BLOCKS:
                dest = base/name
                dest.mkdir()
                (base/f'spent-first-{name}').mkdir()
                save(base/f'grant-first-{name}.json',r.assignment(name))
                save(dest/'assigned.json',r.assignment(name))
                save(dest/'synthetic.json',name)
                data['profiles'][name]['profile'] = pin(name)
                save(dest/'receipts.json',original[name])
                save(dest/'complete.json',pin(original[name]))
            with patch.object(r,'inspect',lambda _,m,i:original[m][i]):
                self.assertEqual(p.predecessor(base),p.FIRST)
            with patch.object(r,'inspect',lambda _,m,i:original[m][1-i]):
                self.assertRaisesRegex(ValueError,'first receipts',p.predecessor,base)

    def test_spent_or_untrusted(self):
        with TemporaryDirectory() as tmp,patch.object(p,'HERE',Path(tmp)),patch.object(p,'predecessor',return_value=p.FIRST):
            root = Path(tmp).resolve()
            for name in r.BLOCKS:
                item = p.assignment(name)
                save(root/f'grant-tail-{name}.json',item)
                (root/name).mkdir()
                self.assertRaisesRegex(ValueError,'release',p.authorize,root,name,pin(r.assignment(name)))
                self.assertEqual(p.authorize(root,name,pin(item)),item)
                (root/name/item['tickets'][-1]['key']).mkdir()
                self.assertRaisesRegex(ValueError,'uncertain',p.authorize,root,name,pin(item))

    def test_fake_native_sessions(self):
        by_model = {}
        for m in r.BLOCKS:
            data = deepcopy(r.locked())
            profile = data['profiles'][m]
            test = {'mode':m}
            profile['profile'] = pin(test)
            client = Box(spec={'native_replan_horizon':profile['horizon']})
            port = r.native.gate if m=='molmo' else r.native.second
            calls = []
            def issue(folder,name,i,c,egl,gpu):
                self.assertEqual((folder,name,c,egl,gpu),(root/m,m,client,1,7))
                calls.append(i)
                # Opposite instructions share a synthetic pair of views within one table,
                # not across tables. No changes to real view or packet checks.
                original = fixtures.Inputs
                def inputs():
                    item = original()
                    item.obs[r.EXT].fill(10+i//2)
                    return item
                with patch.object(fixtures,'Inputs',inputs):
                    return fixtures.sample(m,i)
            with TemporaryDirectory() as tmp,patch.object(p,'HERE',Path(tmp)),\
                    patch.object(p,'predecessor',return_value=p.FIRST),patch.object(p,'locked',return_value=data),\
                    patch.object(r.native,'hardware',return_value=r.DEVICE),\
                    patch.object(r.native.g,'configure',return_value=r.native.g.prior()['stack']),\
                    patch.object(r.native.g.p,'verify_assets',return_value=r.native.first.ASSETS),\
                    patch.object(r,'exclusive_device',return_value=nullcontext(1)),\
                    patch.object(r.sim,'policy_worker',return_value=nullcontext(client)),\
                    patch.object(port,'profile',return_value=test),patch.object(r,'issue',issue),patch('builtins.print'):
                root = Path(tmp).resolve()
                (root/m).mkdir()
                permit = p.assignment(m)
                save(root/f'grant-tail-{m}.json',permit)
                args = Box(run=root,policy=m,release=pin(permit),gpu=7,worker_python=None,dependencies=None)
                p.run(args)
                self.assertEqual(calls,list(range(2,8)))
                by_model[m] = read(root/m/p.PART/'receipts.json')
                self.assertEqual(read(root/m/p.PART/'complete.json'),pin(by_model[m]))
                self.assertRaisesRegex(ValueError,'uncertain',p.run,args)
        report = r.audit.paired('pilot_tail',by_model)
        duplicate = deepcopy(by_model)
        for rows in duplicate.values():
            rows[2]['inputs'][0] = rows[0]['inputs'][0]
            rows[2]['initial'].update(before=rows[0]['inputs'][0],after=rows[0]['inputs'][0])
        self.assertRaisesRegex(ValueError,'indistinguishable',r.audit.paired,'pilot_tail',duplicate)
        self.assertIsNone(report['score'])
        self.assertEqual(report['calls'],dict(molmo=336,tbd=282))


if __name__=='__main__':
    unittest.main()
