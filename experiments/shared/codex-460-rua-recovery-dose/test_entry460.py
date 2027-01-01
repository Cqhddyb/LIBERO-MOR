"""Check the archive-only entry. Never send a packet, load a policy or start physics."""
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(SCRIPTS),str(HERE)]
import vla_diag_rua as api
import recovery460 as reader
import recount460 as independent


def cli(*args,cwd=None):
    return subprocess.run([sys.executable,'-I','-B','-S',api.__file__,*map(str,args)],capture_output=True,cwd=cwd,timeout=160)


class RecoveryEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.path = cls.root/'native.json'
        raw = cli('example','recovery','--out',cls.path,cwd=cls.root)
        if raw.returncode:
            raise ValueError(raw.stderr.decode())
        cls.card = json.loads(raw.stdout)
        cls.report = api.read(cls.path)

    def test_native_export(self):
        self.assertEqual(api.digest(self.report),api.RECOVERY_REPORT)
        self.assertEqual(self.card,reader.card(self.report))
        self.assertEqual(self.card['clock'],'lockstep')
        self.assertFalse(self.card['certified'])
        self.assertEqual((self.card['new_model_calls'],self.card['new_physical_trials']),(0,0))
        self.assertEqual(self.card['requests'],16)
        self.assertEqual(self.card['starts'],8)
        self.assertIn('Repeat 20 (audit only)',api.text_card(self.card))
        self.assertEqual(len(self.report['live_rows']),16)
        self.assertEqual(len(self.report['fixed_rows']),16)
        self.assertNotIn('live_rows',self.card)
        self.assertNotIn('rows',self.card['adaptive']['half']['menu'])

    def test_read_only(self):
        self.assertNotIn('recovery',api.CLI_HOSTS)
        for cmd in ('list','freeze'):
            self.assertNotEqual(cli(cmd,'recovery').returncode,0)
        malformed = self.root/'not-a-kit'
        malformed.write_bytes(b'not a 402 archive')
        self.assertNotEqual(cli('example','recovery','--pairs-zip',malformed).returncode,0)
        self.assertEqual(api.digest(api.read(self.path)),api.RECOVERY_REPORT)

    def test_independent_tolerance_and_protected_contacts(self):
        # 90 mm target; signed progress with contact, followed by a 20 mm residual.
        one = [0]*8+[70_000,0,0,0,4,0,7,0]
        frames = [one]+[one[:12]+[0,0,7,1] for _ in range(279)]
        self.assertTrue(independent.judge(frames,0,90_000)['strict'])
        frames[-1][8] -= 1
        self.assertFalse(independent.judge(frames,0,90_000)['strict'])
        frames[-1][8] += 1
        frames[1][12] = frames[2][12] = 1
        x = independent.judge(frames,0,90_000)
        self.assertTrue(x['low_impact'])
        self.assertFalse(x['strict'])
        frames[3][12] = 1
        self.assertFalse(independent.judge(frames,0,90_000)['low_impact'])

    def test_no_self_issued_certificate(self):
        self.assertEqual(api.RECOVERY_REPORT,independent.NATIVE)
        with api.archive402() as kit:
            out = independent.recount(kit,self.report)
        self.assertEqual(out['executions'],128)
        self.assertEqual(out['adaptive'],32)
        self.assertEqual(out['strict']['A_half'],0)
        self.assertEqual(out['strict']['S_half'],15)
        self.assertEqual(out['strict']['L_half'],16)

    def test_measured_branches(self):
        raw = self.report
        controls = [dict(rows=raw['fixed_rows'])]
        live = [dict(rows=copy.deepcopy(raw['live_rows']))]
        roster = [{k:r[k] for k in ('request','pair','side')} for r in raw['live_rows']]
        with self.assertRaisesRegex(ValueError,'unmatched starts'):
            reader.combine(['all'],controls,live,roster[::-1])
        first = live[0]['rows'][0]['half']['branch']
        first['audit_only']['short'] = not first['audit_only']['short']
        with self.assertRaisesRegex(ValueError,'fixed evidence'):
            reader.combine(['all'],controls,live,roster)

    def test_clock_and_evidence(self):
        for key, entry in self.report['transport'].items():
            early = entry['early_takeovers']
            self.assertEqual(reader.clock([entry],16,early),entry)
            for field in ('replays','sim_ns','returned','captures','wall_minus_sim_ns','wait_ns','switch_to_direct'):
                bad = dict(entry)
                bad[field] -= 1
                with self.assertRaises(ValueError):
                    reader.clock([bad],16,early)
        for name in ('clean','half'):
            self.assertEqual(self.card['adaptive'][name]['menu']['live_success'],
                             self.card['adaptive'][name]['counts']['strict'])
            self.assertIsNone(self.card['adaptive'][name]['menu']['rescue' if name=='clean' else 'harm']['rate'])


if __name__=='__main__':
    unittest.main()
