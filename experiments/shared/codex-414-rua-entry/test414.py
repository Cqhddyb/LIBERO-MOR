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

    def test_sensors_are_counterfactual_not_more_live_episodes(self):
        path = self.root/'sensor.json'
        c = json.loads(cli(app.__file__,'example','sensors','--pairs-zip',self.archives['pairs'],'--out',path))
        self.assertEqual(digest(read(path)),app.SENSOR_REPORT)
        self.assertEqual(c['prior'],app.LIVE_REPORT)
        self.assertEqual((c['new_calls'],c['new_rollouts'],c['online_pace']),(96,0,None))
        d = c['outcomes']['modes']
        self.assertEqual(d['live']['evidence'],'in_loop')
        for name in ('gray','missing','crossed'):
            self.assertEqual(d[name]['evidence'],'branch_lookup')
        self.assertEqual((d['missing']['takeover'],d['missing']['rescue'],d['missing']['damage']),(32,[15,15],[16,16]))
        self.assertEqual((d['gray']['changed'],d['crossed']['changed']),(0,32))
        self.assertIn('New rollouts: 0',app.text_card(c))
        self.assertNotIn('sensors',HOSTS)
        with self.assertRaises(subprocess.CalledProcessError):
            cli(app.__file__,'example','sensors','--pairs-zip',self.upper)
        with self.assertRaises(subprocess.CalledProcessError):
            cli(app.__file__,'freeze','sensors','--all','--upper',self.upper,'--config',CONFIG,
                '--chunk',20,'--plan',self.root/'forbidden-sensors')
        self.assertFalse((self.root/'forbidden-sensors').exists())

    def test_gain_cli_on_real_archived_pair_receipts_without_run(self):
        import gzip
        sys.path.insert(0,str(HERE.parent/'codex-416-rua-translation-gain'))
        import read416 as study
        cat = self.catalogs['pairs']
        base,plans = study.design(cat)
        clean,pin,ev,seal = base['pilot']['hybrid']
        post = json.loads(gzip.decompress((study.HERE/'pilot.json.gz').read_bytes()))['hybrid']
        plan = plans['pilot']['hybrid']
        for k,v in [('normal',clean),('prior',ev),('affected',post)]:
            app.save(self.root/(k+'.json'),v)
        cmd = SCRIPTS/'vla_diag_rua_gain.py'
        args = ['--pairs-zip',self.archives['pairs'],'--clean-plan',self.root/'normal.json','--clean-pin',pin,
                '--clean-evidence',self.root/'prior.json','--clean-seal',seal,'--plan',self.root/'stress.json']
        frozen = json.loads(cli(cmd,'freeze',*args))
        self.assertEqual(frozen['pin'],digest(plan))
        self.assertEqual(read(self.root/'stress.json'),plan)
        scored = json.loads(cli(cmd,'score',*args,'--pin',frozen['pin'],'--evidence',self.root/'affected.json',
                                '--seal',digest(post)))
        self.assertEqual(scored['card']['matched_prefix'],4)
        self.assertEqual(scored['transport']['gain']['switch_to_direct'],4)
        with self.assertRaises(ValueError):
            app.route(plan,frozen['pin'])
        for trial in [base['pilot']['direct'],base['rest']['hybrid']]:
            with self.assertRaises(ValueError):
                study.g.check(cat,trial,plan,frozen['pin'])
        broken = deepcopy(post)
        broken['proposals'][0]['blocks'][0]['changed'] = 1
        with self.assertRaises(ValueError):
            study.g.verify(cat,base['pilot']['hybrid'],plan,frozen['pin'],broken,digest(broken))

    def test_gain_is_a_matched_calibration(self):
        path = self.root/'gain.json'
        c = json.loads(cli(app.__file__,'example','gain','--pairs-zip',self.archives['pairs'],'--out',path))
        self.assertEqual(digest(read(path)),app.GAIN_REPORT)
        self.assertFalse(c['certified'])
        self.assertEqual(c['all_equal'],16)
        for arm,writer in (('direct','direct'),('hybrid','skill')):
            r = c['outcomes'][arm]
            self.assertEqual((r['clean']['strict'],r['requests'],r['starts']),(16,16,8))
            self.assertEqual((r['matched_prefix'],r['unchanged_proposals']),(16,16))
            self.assertEqual(sum(r['transitions'].values()),16)
            self.assertEqual(r['changed_ticks'][writer],640)
            self.assertEqual(c['transport'][arm]['gain']['replays'],16)
        self.assertIn('Same fitted motor',app.text_card(c))
        self.assertNotIn('gain',HOSTS)
        with self.assertRaises(subprocess.CalledProcessError):
            cli(app.__file__,'example','gain','--pairs-zip',self.upper)
        with self.assertRaises(subprocess.CalledProcessError):
            cli(app.__file__,'freeze','gain','--all','--upper',self.upper,'--config',CONFIG,
                '--chunk',20,'--plan',self.root/'forbidden-gain')
        self.assertFalse((self.root/'forbidden-gain').exists())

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
