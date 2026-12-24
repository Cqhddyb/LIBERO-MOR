import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import acceptance as a


class PublicChecks(unittest.TestCase):
    def test_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'artifact.json'
            pin = hashlib.sha256(b'{}').hexdigest()
            self.assertIsNone(a.read_pin(p,None))
            with self.assertRaisesRegex(ValueError,'Missing published'):
                a.read_pin(p,pin)
            p.write_bytes(b'{}')
            self.assertEqual(a.read_pin(p,pin),{})
            with self.assertRaisesRegex(ValueError,'Unregistered'):
                a.read_pin(p,None)
            p.write_bytes(b'null')
            with self.assertRaisesRegex(ValueError,'Changed'):
                a.read_pin(p,pin)
            with self.assertRaisesRegex(ValueError,'Invalid'):
                a.read_pin(p,hashlib.sha256(b'null').hexdigest())
        with self.assertRaisesRegex(ValueError,'requires the original'):
            a.supplemental('05d',{},None)

    def test_public_summary_and_strict_exit(self):
        script = [sys.executable,str(HERE/'acceptance.py'),'--json']
        doc = json.loads(subprocess.check_output(script+['--available']))
        pending = [tag for tag,(_,pin) in a.PROJECTIONS.items() if pin is None]
        self.assertEqual(doc['unpublished'],pending)
        self.assertEqual(doc['all_public_checks_present'],not pending)
        self.assertFalse(doc['physics_repeated'] or doc['official'])
        panels = doc['public_checks']
        self.assertEqual(panels['stage8b']['coverage'],dict(frozen=1024,observed=896,withheld=128))
        self.assertIsNone(panels['stage8b']['formal_gate'])
        self.assertEqual(panels['03+05c-smoke']['matched_starts'],2)
        self.assertEqual(panels['03']['episodes'],560)
        self.assertEqual(panels['03']['clean'],dict(k=53,n=100,rate=0.53))
        self.assertEqual(panels['03']['task_coverage'],[16,15,12,7,3])
        self.assertEqual(panels['07b']['distinct_snapshots'],24)
        self.assertEqual(panels['08b3']['8b']['state_changes']['changed']['k'],0)
        self.assertEqual(panels['08c']['8b']['gray']['full_quartets']['k'],4)
        for name in ('2b','8b'):
            branch = panels['08e']['panels'][name]
            self.assertEqual(branch['pairs']['grip_truth_changed']['discriminating']['k'],1)
            self.assertEqual(branch['quartets']['grip_changed']['possible'],dict(k=0,n=3,rate=0.))
            self.assertIsNone(branch['quartets']['grip_changed']['correct_if_discriminating']['rate'])
            result = panels['08d'][name]
            self.assertEqual((result['calls'],result['controls'],result['distinct_inputs']),(51,24,45))
            self.assertEqual((result['new_episodes'],result['formal_pairs'],result['conflicting_inputs']),(0,0,0))
            self.assertEqual(result['same_views'],dict(external=0,wrist=0,both=0))
            summary = result['scores']
            self.assertEqual(summary['repeat_to_history'],dict(both=0,gain=0,loss=0,neither=3))
            history = summary['by_condition']['history']
            self.assertEqual(history['route_both_correct']['n'],6)
            self.assertEqual(history['route_both_correct']['k'],int(name=='2b'))
            self.assertEqual(history['rule_changed']['k'],1 if name=='2b' else 8)
            self.assertEqual(history['grip_both_correct']['k'],0)
        check = subprocess.run(script,capture_output=True)
        self.assertEqual(check.returncode,2 if pending else 0)
        self.assertEqual(json.loads(check.stdout),doc)
