"""Quartet diagnostics must not turn a marginal rate or a reversed pair into a success."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import core_recount as independent
import external_projection as ext
import factor_binding
from test_core_recount import fake
from test_factor_witness import artificial
from test_sensors import grid
import vla_diag_binding as b


def q(word, strict='0000'):
    return b.Quartet(tuple(word),tuple(x=='1' for x in strict),('shared',))


class Binding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card, cls.rows = grid()

    def test_equal_request_rate_different_joint_outcome(self):
        a = b.summarize([q('ABAA'),q('ABBB')])
        c = b.summarize([q('ABAB'),q('ABBA')])
        left,right = [x['layouts']['swapped'] for x in (a,c)]
        self.assertEqual(left['requested'], right['requested'])
        self.assertEqual(right['requested'],dict(k=2,n=4,rate=.5))
        self.assertEqual([x['changed_ab']['k'] for x in (left,right)], [0,2])
        self.assertEqual([x['outcomes']['four_first']['k'] for x in (a,c)], [0,1])
        self.assertEqual(c['original_by_swapped']['AB']['BA'],1)

    def test_unresolved_is_not_dropped_and_strict_is_independent(self):
        item = b.summarize([q(('A','B','none','other'),'1111'),q('ABAB','1011')])
        x = item['layouts']['swapped']
        self.assertEqual((x['classes']['unresolved'],x['contains_none'],x['contains_other']), (1,1,1))
        self.assertEqual(x['requested']['n'],4)
        self.assertEqual([item['outcomes']['four_'+v]['k'] for v in ('first','strict','joint')],[1,1,0])
        with self.assertRaisesRegex(ValueError,'Four endpoints'):
            b.summarize([q('ABAB','111')])
        with self.assertRaisesRegex(ValueError,'Invalid choices'):
            b.summarize([q('ABAC')])

    def test_reversals_and_comparison_of_paired_starts(self):
        good,bad = q('ABAB','1111'),q('ABBA','0000')
        def data(seq): return {('source',i):v for i,v in enumerate(seq)}
        before,after = data([good,good,bad,bad]),data([good,bad,good,bad])
        pairs = b.by_source(after,before)['all']['paired']['four_joint']
        self.assertEqual([pairs[x] for x in ('both','before_only','after_only','neither')],[1]*4)
        with self.assertRaisesRegex(ValueError,'Unmatched'):
            b.by_source(after,data([good]))

    def test_core_and_matched_order(self):
        r = b.binding_report(self.card,self.rows[::-1],(self.card,self.rows))
        self.assertEqual(r['all']['quartets'],25)
        self.assertEqual(r['all']['paired']['four_first']['both'],25)
        self.assertEqual(r['all']['outcomes']['four_joint']['k'],5)
        self.assertEqual(len(r['by_source']),5)
        self.assertIn('Kept',b.render(r))
        self.assertEqual(b.render(r),b.render(json.loads(json.dumps(r,sort_keys=True))))

    def test_core_rejects_malformed_and_unmatched(self):
        item = self.card['spatial_language_signatures']['quartets'][0]
        pg = item['pair_group_id']
        for bad in ('missing','handover','both','target','duplicate'):
            rows = deepcopy(self.rows)
            group = {r['probe']:r for r in rows if r['pair_group_id']==pg}
            if bad=='missing': rows.remove(group['s0'])
            if bad=='duplicate': rows.append(group['s0'])
            if bad in ('handover','both'): group['s0']['handover_state_sha256']='0'*64
            if bad=='both': group['C2_rebind']['handover_state_sha256']='0'*64
            if bad=='target': group['C1_spatial']['primary_targets']=['wrong']
            with self.assertRaises(ValueError, msg=bad):
                b.binding_report(self.card,rows,(self.card,self.rows))
        card = deepcopy(self.card)
        card['diagnostics']['binding']['all']['signatures']['ABAB'] -= 1
        with self.assertRaisesRegex(ValueError,'Disagreement'):
            b.binding_report(card,self.rows)
        with self.assertRaisesRegex(ValueError,'manifests'):
            prior = dict(self.card,provenance=dict(self.card['provenance'],manifest_sha256='0'*64))
            b.binding_report(self.card,self.rows,(prior,self.rows))

    def test_nc_smoke_and_no_invented_denominator(self):
        cli = [sys.executable,str(HERE.parents[2]/'scripts/vla_diag.py'),'binding','--out',str(HERE/'smoke')]
        data = json.loads(subprocess.check_output(cli))
        self.assertEqual(data['status'],'untested')
        self.assertNotIn('all',data)
        self.assertEqual(subprocess.check_output(cli+['--markdown'],text=True),b.render(data))
        card = dict(self.card,spatial_language_signatures=dict(status='NC'))
        self.assertNotIn('all',b.binding_report(card,[]))
        with self.assertRaisesRegex(ValueError,'NC'):
            b.binding_report(self.card,self.rows,(card,[]))

    def test_public_example_by_source_and_two_shared_switches(self):
        card,_,rows = ext.unpack(json.loads((HERE/'external_core.json').read_bytes()))
        report = b.binding_report(card,rows)
        total = report['all']
        self.assertEqual([total['layouts'][k]['changed_ab']['k'] for k in b.LAYOUTS],[3,3])
        self.assertEqual(total['original_by_swapped']['AB']['BA'],2)
        self.assertEqual(total['layouts']['swapped']['classes'],dict(AB=0,BA=3,AA=0,BB=8,unresolved=14))
        self.assertEqual(total['outcomes']['swapped_strict']['k'],0)
        for name in b.LAYOUTS:
            sources = [k for k,g in report['by_source'].items() if g['layouts'][name]['changed_ab']['k']]
            self.assertEqual(sources,['object_04_cream_cheese'])
        self.assertIn('3/5',b.render(report))

    def test_independent_witness_catches_mixed_pairs_and_local_drift(self):
        real,_,observed = ext.unpack(json.loads((HERE/'external_core.json').read_bytes()))
        with self.assertRaisesRegex(ValueError,'handover'):
            b.binding_report(real,observed,(self.card,self.rows))
        prior = fake()
        rows = deepcopy(self.rows)
        item = next(r for r in rows if r['probe']=='C1C2_swapped_B' and r['init_index']==2)
        item['probe_events'].update(first_grasp_instance='outside_pair',first_grasp_label='other')
        spec,_ = ext.header(prior['run'])
        c = ext.v.assemble_card(rows,prior['run'],spec)
        doc = ext.pack(c,rows)
        report = b.binding_report(c,rows,(self.card,self.rows))
        self.assertEqual(report['all']['paired']['four_first']['before_only'],1)
        independent.check_binding(doc,report,prior)
        for bad in ('joint','matrix','source','order'):
            copy = deepcopy(report)
            if bad=='joint': copy['all']['outcomes']['four_joint']['n'] -= 1
            if bad=='matrix': copy['all']['original_by_swapped']['AB']['BA'] -= 1
            if bad=='source': next(iter(copy['by_source'].values()))['layouts']['original']['contains_none'] += 1
            if bad=='order': copy['all']['paired']['four_first']['before_only'] -= 1
            with self.assertRaisesRegex(ValueError,'binding cells',msg=bad):
                independent.check_binding(doc,copy,prior)

    def test_validation_only_no_controls_or_partial_block(self):
        doc,_ = artificial()
        r = factor_binding.report(doc)
        self.assertEqual(len(r['runs']),26)
        for run in r['runs']:
            self.assertEqual(run['all']['quartets'],30)
            self.assertEqual([x['quartets'] for x in run['by_source'].values()],[10]*3)
        for block in doc['rows']:
            for key, row in zip(factor_binding.fs.dev_keys(block['key'][0]), block['dev'],strict=True):
                if key[1] < 40: row[0]='other'
        self.assertEqual(r, factor_binding.report(doc))
        doc['rows'].pop()
        with self.assertRaises(ValueError):
            factor_binding.report(doc)
