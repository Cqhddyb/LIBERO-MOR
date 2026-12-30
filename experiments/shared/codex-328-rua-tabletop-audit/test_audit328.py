"""Only checked public controls and synthetic sessions. No registered model, GPU or simulator."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_tabletop_audit as audit
from vla_diag_rua_tabletop_audit import t,pin,wire
sys.path.insert(0,str(t.HERE))
from test_tabletop322 import fixture


def sample(plan,stops=None):
    rows = [fixture(plan,i,(stops or {}).get(i,3)) for i in range(16)]
    return dict(plan=plan,records=rows,digest=pin(rows))


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = t.make_plan(pin('test-only-model'),pin('test-only-executable'))
        cls.doc = sample(cls.plan)
        cls.lock = pin(cls.plan)
        cls.seal = pin(cls.doc)

    def test_public_controls_rebuild_without_pooling(self):
        r = audit.controls()
        audit.verify(r,audit.HERE/'controls.json')
        self.assertEqual(pin(r),'c518451c1c19e16e49a3735c9a04699d9ea4c43d343e3a1db2ec987024adfedc')
        self.assertIsNone(r['score'])
        self.assertIsNone(r['host_self_test']['score'])
        self.assertEqual(r['host_self_test']['grants']['complete_paths'],0)
        self.assertEqual(r['camera']['branches'],328)
        self.assertEqual(r['pilot']['physical']['intent_references'],16)
        self.assertEqual(r['remainder']['physical']['intent_references'],640)
        self.assertIn('0/57','\n'.join(audit.describe_controls(r)))
        self.assertEqual(r['pilot']['transmission']['modes']['q7']['outcomes']['strict']['required']['11'],1)

    def test_no_relabeling_a_smoke_test_or_scripted_worker(self):
        d = t.archive(audit.smoke.HERE/'stops.json.gz')
        with self.assertRaisesRegex(ValueError,'self-test'):
            audit.participant(d,pin(d['plan']),audit.STOP_LEDGER)
        for ref in (audit.smoke.plan()['config'],t.panel.config()):
            for k in ('participant','peer'):
                cfg = dict(self.plan['config'])
                cfg[k] = ref[k]
                p = t.make_plan(cfg['participant'],cfg['peer'])
                d = sample(p)
                with self.assertRaisesRegex(ValueError,'self-test'):
                    audit.participant(d,pin(p),pin(d))

    def test_registration_seal_panel_and_denominator(self):
        for lock,seal in [(pin(0),self.seal),(self.lock,pin('different'))]:
            self.assertRaises(ValueError,audit.participant,self.doc,lock,seal)
        for key,val in [('panel','transfer'),('roster',pin('wrong')),('worker_receipts',True)]:
            d = deepcopy(self.doc)
            d['plan'][key] = val
            self.assertRaises(ValueError,audit.participant,d,pin(d['plan']),pin(d))
        d = deepcopy(self.doc)
        d['records'].pop()
        d['digest'] = pin(d['records'])
        self.assertRaises(ValueError,audit.participant,d,self.lock,pin(d))

    def test_worker_is_mandatory_exactly_for_dedicated_identity(self):
        for data,seal in [({},None),(None,pin({})),({},pin({}))]:
            self.assertRaises(ValueError,audit.participant,self.doc,self.lock,self.seal,data,seal)
        plan = t.make_plan(t.EIGHT,self.plan['config']['peer'])
        d = sample(plan)
        for data,seal in [(None,None),({},None),({},pin(0)),({},pin({}))]:
            self.assertRaises(ValueError,audit.participant,d,pin(plan),pin(d),data,seal)

    def test_clocks_and_earliest_loss_keep_both_stops(self):
        d = sample(self.plan,{0:1,1:2})
        r = audit.participant(d,self.lock,pin(d))
        self.assertEqual(r['proof'],'declared')
        self.assertNotIn('remainder',r)
        h = r['host']
        self.assertEqual(pin(h),r['decisions']['host_report'])
        self.assertEqual(h['grants']['by_boundary'],[16,15,14])
        self.assertEqual(h['timing']['sim']['total'],630_000_000_000)
        self.assertIsNone(h['timing']['worker_per_call'])
        self.assertIsNone(h['adapter']['model_compute_ns'])
        self.assertIn('worker service unknown','\n'.join(audit.describe_participant(r)))
        for k,v in r['decisions']['outcomes'].items():
            self.assertEqual(sum(v['partition'].values()),16)
            self.assertEqual(v['partition']['finished'],h['score']['total'][k])

    def test_cli_recheck_json_and_reject_duplicate_or_altered_summary(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            ledger = d/'ledger.json'
            ledger.write_bytes(wire.encode(self.doc)+b'\n')
            cmd = [sys.executable,'-B','-I','-S',audit.__file__,'participant','--plan',self.lock,
                   '--ledger',ledger,'--seal',self.seal]
            report = d/'report.json'
            report.write_bytes(subprocess.check_output(cmd+['--json'],cwd=tmp))
            r = json.loads(report.read_bytes())
            self.assertEqual(pin(r),pin(audit.participant(self.doc,self.lock,self.seal)))
            self.assertIn(pin(r).encode(),subprocess.check_output(cmd+['--verify',report],cwd=tmp))
            report.write_bytes(wire.encode(dict(r,role='controls')))
            self.assertRaises(ValueError,audit.verify,r,report)
            report.write_bytes(b'{"role":0,'+wire.encode(r)[1:])
            self.assertRaises(ValueError,audit.verify,r,report)


if __name__=='__main__':
    unittest.main()
