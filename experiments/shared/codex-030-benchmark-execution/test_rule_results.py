"""Recompute recorded rule controls; separate from preflight fixtures."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import rule_controls as audit
import vla_diag_rulecheck as r


class RecordedRules(unittest.TestCase):
    def test_published_pair_and_public_gray_scoring(self):
        pins = ['9df14e3eb9261237acb49b1c7c60eb7b1aa5edc1955ed76199f87cf9487f50c0',
                '1b661f4f607fa4013f3d45245a0001c1422204fd181d22ef774b848788f49c38']
        raw = subprocess.check_output([sys.executable,str(HERE/'rule_controls.py'),'verify'])
        self.assertEqual(r.sha(raw.replace(b'\r\n',b'\n')),
                         '5195722885dbca1a892aa1efbb85275c5a0081ed43a51f37e01b6302c809edeb')
        for i,(size,summary) in enumerate(zip(audit.PINS,json.loads(raw),strict=True)):
            data = (HERE/f'rules_{size}.json').read_bytes()
            self.assertEqual(r.sha(data),pins[i])
            contexts = json.loads(data)['contexts']
            answers = [dict(id=uid,answer=ans) for uid,_,ans,_ in contexts[audit.GRAY]['attempts']]
            self.assertEqual(r.summarize([answers]),summary['gray'])
            self.assertEqual(summary['gray']['full_quartets'],r.fraction(3+i,4))
            self.assertEqual(summary['stored_rgb']['full_quartets'],r.fraction([1,28][i],28))
            # Exploratory error localization, not a further independent test.
            errors = []
            for scene in contexts.values():
                for uid,_,ans,_ in scene['attempts']:
                    _,_,holding,t,_ = r.grid()[uid]
                    if ans!=(t if holding else r.other(t)):
                        errors.append((holding,t,ans))
            self.assertEqual(errors,[(False,'PLATE','PLATE')]*[28,0][i])
