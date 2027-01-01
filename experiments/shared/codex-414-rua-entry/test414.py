"""Exercise native plan compatibility without loading a policy or executing control."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua as app
from vla_diag_rua import digest, read, source, HOSTS, EXAMPLES

CONFIG = digest(['414','non-executable fixture'])
GROUPS = dict(pairs='367-00',contacts='410-00')
EXPECTED = dict(pairs='f10611412ff83ed77cfcd44e9446e89fb6b9d7ddca7af5dc1c35c4716afad175',
                contacts='f3c6cb7bb5be18036e518fe63a7e96dcc3013a9e1cabd4bc7b41fbff91479574')


def cli(script,*args):
    return subprocess.run([sys.executable,'-B','-I','-S',str(script),*map(str,args)],check=True,
                          capture_output=True,timeout=120).stdout


def example(panel):
    prefix,pin,seal = EXAMPLES[panel]
    p = HERE.parent/(prefix+'.json')
    e = HERE.parent/(prefix+'.json.gz')
    return read(p),pin,app.contacts.ref.read(e),seal


class Entry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.upper,cls.skill = [cls.root/(name+'.py') for name in ('upper','skill')]
        for f in (cls.upper,cls.skill):
            f.write_text(f'raise RuntimeError("{f.stem} must not load")\n',encoding='ascii')
        import bundle402
        z = cls.root/'402.zip'
        z.write_bytes(bundle402.payload()[0])
        cls.archives = dict(contacts=None,pairs=z)
        cls.catalogs = {k:app.catalog(k,v) for k,v in cls.archives.items()}

    def test_rosters(self):
        for k,counts in [('pairs',[203,406,20,4]),('contacts',[15,60,8,4])]:
            d = app.inventory(self.catalogs[k])
            self.assertEqual([d[x] for x in ('starts','requests','meanings','work_surfaces')],counts)
            self.assertNotIn('410-11',[x['id'] for x in d['groups']])
        with self.assertRaises(ValueError):
            app.catalog('contacts',self.archives['pairs'])

    def test_plans_are_byte_identical_to_native_cli(self):
        args = ['--upper',self.upper,'--skill',self.skill,'--config',CONFIG,'--chunk',20]
        for k,api in HOSTS.items():
            path = self.root/(k+'.json')
            old = self.root/(k+'-native.json')
            z = self.archives[k]
            out = cli(app.__file__,'freeze',k,'--group',GROUPS[k],*args,'--plan',path,
                      *(['--pairs-zip',z] if z else []))
            cli(api.__file__,*([z] if z else []),'freeze','--pair' if z else '--quartet',GROUPS[k],*args,'--plan',old)
            self.assertEqual(path.read_bytes(),old.read_bytes())
            self.assertEqual(json.loads(out)['pin'],digest(read(old)))

    def test_examples_have_native_reports(self):
        for k,z in self.archives.items():
            path = self.root/(k+'-report.json')
            out = json.loads(cli(app.__file__,'example',k,'--out',path,*(['--pairs-zip',z] if z else [])))
            self.assertEqual(out['report_sha256'],EXPECTED[k])
            self.assertEqual(digest(read(path)),EXPECTED[k])
            self.assertTrue(out['example'])
            self.assertFalse(out['certified'])
            text = app.text_card(out)
            self.assertIn('Not a model score',text)
            self.assertIn('Terminal pass but strict fail: 4/4' if k=='contacts' else 'Low impact: 0/2',text)
            self.assertEqual(out['outcomes']['strict'],0)
            t = out['transport']
            self.assertEqual(t['returned'],7*t['episodes'])
            self.assertEqual(t['switch_to_direct'],6*t['episodes'])
            with self.assertRaises(FileExistsError):
                app.score(*example(k),z,path)

    def test_live_is_read_only(self):
        path = self.root/'live.json'
        result = json.loads(cli(app.__file__,'example','live','--pairs-zip',self.archives['pairs'],'--out',path))
        self.assertEqual(digest(read(path)),app.LIVE_REPORT)
        self.assertEqual(result['report_sha256'],app.LIVE_REPORT)
        text = app.text_card(result)
        self.assertIn('Rescued: 15/15',text)
        self.assertIn('Replay receipts: 32/32',text)
        self.assertNotIn('live',HOSTS)
        self.assertNotIn('Not a model score',text)
        for args in [('list','live'),('freeze','live','--all','--upper',self.upper,'--config',CONFIG,
                                     '--chunk',20,'--plan',self.root/'forbidden')]:
            with self.assertRaises(subprocess.CalledProcessError):
                cli(app.__file__,*args)
        self.assertFalse((self.root/'forbidden').exists())
        wrong = self.root/'untrusted.zip'
        wrong.write_bytes(b'unrelated content')
        with self.assertRaises(subprocess.CalledProcessError):
            cli(app.__file__,'example','live','--pairs-zip',wrong)

    def test_refuse_mixed_and_incomplete(self):
        p,pin,e,seal = example('contacts')
        bad = dict(p,registration={})
        with self.assertRaises(ValueError):
            app.route(bad,digest(bad))
        for args in [(p,'a'*64,e,seal),(p,pin,e,'0'*64),(p,pin,*example('pairs')[2:])]:
            with self.assertRaises(ValueError):
                app.score(*args)
        broken = deepcopy(e)
        broken['traces'].pop()
        with self.assertRaises(ValueError):
            app.score(p,pin,broken,digest(broken))
        with self.assertRaises(ValueError):
            HOSTS['contacts'].freeze(self.catalogs['contacts'],['367-00'],source(self.upper),None,CONFIG,20)

    def test_only_route_to_original_dispatch(self):
        for k,name in [('contacts','vla_diag_contact_runtime'),('pairs','vla_diag_pair_runtime')]:
            api,cat,z = HOSTS[k],self.catalogs[k],self.archives[k]
            plan = api.freeze(cat,[GROUPS[k]],source(self.upper),None,CONFIG,20)
            fake = Mock()
            with patch.dict(sys.modules,{name:fake}):
                with self.assertRaises(ValueError):
                    app.execute(plan,digest(plan),self.skill,None,self.root,z)
                p,pin,_,_ = example(k)
                probes = HERE.parent/'codex-403-atlas-paired-hybrid-host'
                with self.assertRaises(ValueError):
                    app.execute(p,pin,probes/'probe_upper.py',probes/'probe_skill.py',self.root,z)
                fake.dispatch.assert_not_called()
                app.execute(plan,digest(plan),self.upper,None,self.root,z)
                fake.dispatch.assert_called_once_with(cat,plan,digest(plan),self.root,self.upper,None)


if __name__=='__main__':
    unittest.main()
