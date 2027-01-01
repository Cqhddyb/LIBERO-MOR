"""No policies, controls, jobs, reservation or release. Only archived 439/441 and synthetic data."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
S = HERE.parents[2]/'scripts'
sys.path.insert(0,str(S))
import vla_diag_rua as app
from vla_diag_rua import lift, load_window, digest, read, save, source


def cli(script,*args):
    return subprocess.run([sys.executable,'-B','-I','-S',str(script),*map(str,args)],check=True,
                          capture_output=True,timeout=120).stdout


def archived(number,mode):
    base = HERE.parent/load_window.EXAMPLES[number][0]
    p = read(base/'release.json')['plans'][mode]
    r = read(base/'report.json')
    seal = r['seals'][mode] if number=='439' else r['routes'][mode]['seal']
    return p,digest(p),base/(mode+'.json.gz'),seal


class Entry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.cat = lift.catalog()
        cls.upper = cls.root/'brain.py'
        cls.upper.write_bytes(b'raise RuntimeError("must not import")\n')
        cls.asset = cls.root/'asset.bin'
        cls.asset.write_bytes(b'artificial')
        cls.config = lift.sha(cls.asset.read_bytes())

    def test_prior_routes_stay_closed(self):
        p,pin,_,_ = archived('441','keep')
        self.assertEqual(app.panel_for(p,pin),'lift')
        self.assertNotIn('lift',app.HOSTS)
        with self.assertRaises(ValueError):
            app.route(p,pin)
        with self.assertRaises(ValueError):
            app.panel_for(p,'1'*64)
        mixed = dict(p,registration={})
        with self.assertRaises(ValueError):
            app.panel_for(mixed,digest(mixed))
        with self.assertRaises(ValueError):
            app.catalog('lift',self.upper)

    def test_listing_and_native_plan_bytes(self):
        listing = json.loads(cli(app.__file__,'list','lift'))
        self.assertEqual(listing['catalog'],digest(self.cat))
        self.assertEqual((listing['requests'],listing['starts'],listing['meanings']),(64,16,8))
        self.assertTrue(all(r['axis']=='lift_return' for r in listing['groups']))
        for group, flags in [('one',['--group','438-00']),('all',['--all'])]:
            f,g = [self.root/(group+s+'.json') for s in ('unified','native')]
            args = ['--config',self.config,'--chunk',10,'--upper',self.upper]
            o = json.loads(cli(app.__file__,'freeze','lift',*flags,*args,'--plan',f))
            cli(lift.__file__,'freeze',*['--quartet' if s=='--group' else s for s in flags],*args,'--plan',g)
            self.assertEqual(f.read_bytes(),g.read_bytes())
            self.assertEqual(digest(read(g)),o['pin'])
            self.assertEqual(o['requests'],4 if group=='one' else 64)

    def test_dispatch_only_to_substitute(self):
        import vla_diag_rua_lift_runtime as rt
        p = lift.freeze(self.cat,['438-00'],source(self.upper),None,self.config,10)
        pin = digest(p)
        with patch.object(rt,'dispatch',autospec=True) as stub:
            app.execute(p,pin,self.upper,None,self.root,asset=self.asset)
            stub.assert_called_once_with(self.cat,p,pin,self.root,self.upper,None,self.asset)
            stub.reset_mock()
            q,token,_,_ = archived('441','open')
            with patch.object(app,'source',side_effect=[q['actor'][k] for k in ('upper','skill')]):
                with self.assertRaisesRegex(ValueError,'score-only'):
                    app.execute(q,token,self.upper,self.upper,self.root)
            stub.assert_not_called()

    def test_native_equivalence(self):
        windows = load_window.example(self.cat)
        for name, expected in windows.items():
            p,pin,path,seal = archived(*name.split('-'))
            ev = app.contacts.ref.read(path)
            native = lift.verify(self.cat,p,pin,ev,seal)
            with patch.object(app,'catalog',return_value=self.cat):
                short = app.score(p,pin,ev,seal)
            self.assertEqual(short['report_sha256'],digest(native))
            self.assertEqual(short['windows'],expected)
            self.assertEqual(short['windows_sha256'],digest(expected))
            self.assertTrue(short['example'])
            self.assertEqual(short['outcomes']['strict'],native['card']['episodes']['strict'])
            self.assertIn('High loss: '+('n/a' if name.startswith('439') else ('4/4' if name=='441-open' else '0/4')),
                          app.text_card(short))
            self.assertEqual(short['transport']['wall_ns'],native['transport']['wall_ns'])

    def test_cli_score_read_only(self):
        out,plan = self.root/'out.json',self.root/'plan.json'
        p,pin,path,seal = archived('441','open')
        save(plan,p)
        example = json.loads(cli(app.__file__,'example','lift','--out',out))
        summary = json.loads(cli(app.__file__,'score','--plan',plan,'--pin',pin,'--evidence',path,'--seal',seal))
        self.assertEqual(example,summary)
        self.assertEqual(digest(read(out)),example['report_sha256'])
        self.assertIn('First tick: 0   Ticks 2-10: 4',app.text_card(example))
        with self.assertRaises(subprocess.CalledProcessError):
            cli(app.__file__,'example','lift','--out',out)

    def test_bad_ledger_or_seal(self):
        p,pin,path,seal = archived('441','open')
        ev = app.contacts.ref.read(path)
        wrong = deepcopy(ev)
        wrong['units'][0]['blocks'][15]['grip']='a'*64
        partial = dict(ev,units=ev['units'][:-1])
        with patch.object(app,'catalog',return_value=self.cat):
            for doc,expected in ((ev,'0'*64),(wrong,seal),(wrong,digest(wrong)),(partial,digest(partial))):
                with self.assertRaises(ValueError):
                    app.score(p,pin,doc,expected)


if __name__=='__main__':
    unittest.main()
