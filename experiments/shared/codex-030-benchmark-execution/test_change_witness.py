"""Independent 09c arithmetic: preserve version direction, joint opportunities and clean anchors."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import change_witness as w
import external_projection as ext
from test_core_recount import fake
from test_sensors import grid
from vla_diag_compare import compare_panels


def synthetic(version):
    # One swapped gain, one clean loss. Only one version puts both on the same start.
    _, rows = grid()
    spec, _ = ext.header(fake()['run'])
    first_task = next(r['task_uid'] for r in rows if r['probe'] == w.SWAP)
    for r in rows:
        i, p = r['init_index'], r['probe']
        if r['task_uid'] == first_task:
            if p == 's0':
                ok = i in ({0, 2} if version == 0 else {0} if version == 1 else {2})
            elif p == w.SWAP:
                ok = i == 2 and version != 0
            else:
                continue
            r['score'].update(strict=ok, goal_maintained=ok, strict_first=r['score']['goal_first']+9,
                              followed=True, strict20=True, endpoint_strict_loss=not ok)
        if p == w.SLIP and version:
            r['probe_events'].update(c3b_confirmed_drop=i in (0, 3), c3b_regrasp_after_drop=i==0,
                                     c3b_relift_after_drop=i==0)
    if version:
        # Stage reports count membership in the entire requested set, not just the first target.
        multi = [r for r in rows if len(r['primary_targets']) > 1]
        multi[0]['probe_events']['first_grasp_instance'] = multi[0]['primary_targets'][1]
        multi[1]['probe_events']['first_grasp_label'] = 'other'
        rows.reverse()
    meta = dict(fake()['run'], ledger_sha256=str(version)*64)
    card = ext.v.assemble_card(rows, meta, spec)
    return (card, rows), ext.pack(card, rows)


class PolicyWitness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundles, cls.docs = zip(*(synthetic(i) for i in range(3)))
        cls.comparison = compare_panels(*cls.bundles[:2])

    def test_isolated_self_comparison(self):
        doc = json.loads((HERE/'external_core.json').read_bytes())
        c, _, rows = ext.unpack(doc)
        generated = compare_panels((c, rows), (c, rows))
        cmd = [sys.executable, '-I', '-S', str(HERE/'change_witness.py'), '03']
        self.assertEqual(json.loads(subprocess.check_output(cmd)), generated)
        self.assertEqual(w.check(doc, doc, generated),
                         '6b3df09a1045218e5ffca5db0e00b1fe7239dd71b6d28702787edc5c3742b1ae')
        self.assertTrue(all(not (p['strict']['before_only'] or p['strict']['after_only'])
                            for p in generated['by_probe'].values()))

    def test_equal_totals_do_not_imply_a_shared_loss(self):
        before, shared, separate = self.docs
        a, b = [w.recount(before, x)['by_probe'] for x in (shared, separate)]
        for p in ('s0', w.SWAP):
            self.assertEqual(a[p]['strict'], b[p]['strict'])
        self.assertEqual([x[w.SWAP]['probe_by_clean_before_after']['01']['10'] for x in (a,b)], [1,0])
        self.assertEqual(w.recount(before, shared), self.comparison)
        self.assertEqual(w.recount(before, separate), compare_panels(self.bundles[0], self.bundles[2]))
        self.assertEqual(sum(sum(row.values()) for row in a[w.SWAP]['probe_by_clean_before_after'].values()),25)

    def test_own_and_common_drop_opportunities(self):
        r = w.recount(*self.docs[:2])['by_probe'][w.SLIP]['recovery']
        self.assertEqual([r[k+'_strict_given_own_confirmed']['n'] for k in ('before','after')], [24,16])
        self.assertEqual(r['given_both_confirmed']['strict']['n'],8)
        empty = w.transition({'a'}, {'b'}, set())
        self.assertIsNone(empty['before']['rate'])
        self.assertIsNone(empty['delta'])

    def test_full_panel_direction_and_pins(self):
        arms = ('zero','A0D0','A0D1')
        inputs = {a: dict(base=d,arm=a) for a,d in zip(arms,self.docs)}
        prod = dict(zip(arms, self.bundles))
        pairs = {a+'-to-'+b:compare_panels(prod[a],prod[b]) for a,b in w.PAIRS}
        pins = {name:w.digest(data) for name,data in pairs.items()}
        panel = dict(policies=inputs, comparisons_sha256=pins)
        self.assertEqual(w.verify('09b',panel,pairs),pins)
        with self.assertRaisesRegex(ValueError,'commitments'):
            w.verify('09b',dict(panel,comparisons_sha256={}),pairs)
        with self.assertRaisesRegex(ValueError,'panel'):
            w.verify('09b',panel,{})
        with self.assertRaisesRegex(ValueError,'comparison'):
            w.check(self.docs[1],self.docs[0],self.comparison)
        rep = dict(base=self.docs[0], arm='repeat')
        self_diff = compare_panels(self.bundles[0], self.bundles[0])
        self.assertEqual(w.verify('05d',rep,self_diff,self.docs[0]),{'03-to-repeat':w.digest(self_diff)})
        with self.assertRaisesRegex(ValueError,'instrumentation'):
            w.verify('05d',rep,self_diff,self.docs[1])

    def test_reject_broken_pairing_and_wrong_joint_events(self):
        for mode in ('handover','missing','nc','mutated','own','coverage'):
            doc, result = deepcopy(self.docs[1]), deepcopy(self.comparison)
            if mode == 'handover':
                doc['handover_by_index'][0] = 'a'*64
                doc['bindings_sha256'] = w.digest([doc['handover_by_index'],doc['non_timing_ledger_sha256'],doc['run']])
            elif mode == 'missing': doc['rows'].pop()
            elif mode == 'nc': doc['run']['nc'] = {'C2_rebind':80}
            elif mode == 'mutated': result['by_probe'][w.SWAP]['probe_by_clean_before_after']['01']['10'] -= 1
            elif mode == 'own': result['by_probe'][w.SLIP]['recovery']['given_both_confirmed']['strict']['n'] = 16
            else: result['task_coverage']['tasks_with_at_least']['1']['after_only'] += 1
            with self.assertRaises(ValueError, msg=mode):
                w.check(self.docs[0],doc,result)
