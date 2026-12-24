"""The human-readable view must agree with the underlying verified bundles."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(HERE),str(SCRIPTS)]
import motion_projection as mp
import vla_diag_report as view


class Readable(unittest.TestCase):
    def test_entry_point_and_projection_agree(self):
        previous,now = HERE/'smoke',HERE/'motion_smoke'
        cmd = [sys.executable,str(SCRIPTS/'vla_diag.py'),'report','--out',str(now),'--before',str(previous)]
        actual = subprocess.check_output(cmd,text=True)
        prior = mp.base.project(previous)
        out = mp.repeat_report(prior,mp.project(now,'repeat'),core=False)
        expected = view.render(**out['repeat'],before=mp.base.rebuild(prior)[0],diff=out['changes'])
        self.assertEqual(actual,expected)
        self.assertIn('Interface check only',actual)
        self.assertIn('| `C2_rebind` | 0/1 | 0 | 1 | 0/1 | 1 | 1/1 | 1/1 |',actual)
        self.assertIn('| `C2_rebind` | 0/1 | 0/1 | 0 | 0 | 0 | 0/1 | 0/1 |',actual)
        self.assertIn('Strict without path',actual)
        self.assertNotIn(str(HERE),actual)

    def test_no_motion_no_opportunities_and_mismatched_handover(self):
        old = HERE.parent/'codex-029-user-benchmark/smoke'
        text = view.report(old)
        for title in ('no opportunities','not observed','Binding quartets: untested','Pace untested'):
            self.assertIn(title,text)
        self.assertNotIn('0/0',text)
        with self.assertRaisesRegex(ValueError,'Handover mismatch'):
            view.report(HERE/'smoke',old)

    def test_tamper_and_markdown_injection(self):
        doc = json.loads((HERE/'smoke/card.json').read_bytes())
        doc['provenance']['adapter']['interface']['name'] = '`\n<img src="evil">'
        self.assertNotIn('<',view.identity(doc))
        self.assertNotIn('\n',view.identity(doc))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'data'
            shutil.copytree(HERE/'smoke',folder)
            (folder/'card.json').write_text(json.dumps(doc),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'Card mismatch'):
                view.report(folder)

    def test_equal_totals_different_coverage(self):
        distributed = dict(clean_hits_by_task=dict.fromkeys(range(20),1),tasks_at_least_1_to_5=[20,0,0,0,0])
        concentrated = dict(clean_hits_by_task={i:5 if i<4 else 0 for i in range(20)},tasks_at_least_1_to_5=[4]*5)
        self.assertIn('20/20, 0/20',view.coverage(distributed))
        self.assertIn('4/20, 4/20',view.coverage(concentrated))
        with self.assertRaisesRegex(ValueError,'Coverage drift'):
            view.coverage(dict(distributed,tasks_at_least_1_to_5=[0]*5))

    def test_non_consumed_probe_stays_nc(self):
        data = mp.project(HERE/'motion_smoke','repeat')
        reports,_ = mp.unpack(data,'repeat')
        reports['card']['probes']['C4b_wrist_blackout']['status'] = 'NC'
        text = view.render(**reports)
        self.assertIn('NC (not applicable): `C4b_wrist_blackout`.',text)
        self.assertNotIn('| `C4b_wrist_blackout` |',text)
        bad = deepcopy(reports)
        bad['motion']['card_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError,'Mixed report inputs'):
            view.render(**bad)
