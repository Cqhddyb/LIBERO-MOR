from copy import deepcopy
import json
import unittest

from fixture148 import demo,digest,gate,HERE
import ood_exposure_provenance_gate as old
import test_ood_exposure_provenance_gate as old_test

PIN = '826ddb3471fde02a44fa37df651bbd96d4c5fa98dac8e1e62ba173589093be86'


def run(doc):
    return gate.audit(doc,digest(doc))


class PairTests(unittest.TestCase):
    def test_target_screen_reproduces(self):
        import screen148
        x = screen148.recount()
        self.assertEqual(digest(x),'86a65fa276b4802e65a9568850668012c7ee9aa5ec6283b4d25f44b92b1179d0')
        self.assertEqual(json.loads((HERE/'screen.json').read_bytes()),x)
        self.assertEqual((x['screened_pairs'],x['passed_target_screen'],x['unseen_target_sr']),(1440,0,None))

    def test_positive_is_stage_only(self):
        data = json.loads((HERE/'synthetic.json').read_bytes(),object_pairs_hook=gate.strict_object)
        self.assertEqual(data,demo())
        result = gate.audit(data,PIN)
        self.assertEqual((result['eligible'],result['model_scores']),(1,0))
        self.assertEqual(result['outside_stage'],'unknown')
        self.assertFalse(result['object_identity_unseen_claim_allowed'])
        self.assertFalse(result['architecture_vs_exposure_conclusion_allowed'])

    def test_external_pin_and_structure(self):
        x = demo()
        x['training']['complete'] = False
        self.assertRaises(ValueError,gate.audit,x,PIN)
        self.assertEqual(run(x)['pairs']['target-switch']['status'],'unknown')
        self.assertRaises(ValueError,gate.strict_object,[('a',1),('a',2)])
        for patch in [dict(scope='operator'),dict(weights=digest('other')),dict(expected=5)]:
            x = demo()
            x['training'].update(patch)
            self.assertRaises(ValueError,run,x)

    def test_crossed_records(self):
        for name,value in dict(weights=digest('other'),model='different',stage='other',condition_hidden=False,
                               template='push',source='other',layout='left',seed=0,start='C',ticks=279,
                               control_hz=10,geometry_sha256=digest('different'),target='pear',id='unmapped').items():
            with self.subTest(name=name):
                x = demo()
                x['requests'][1][name] = value
                self.assertRaises(ValueError,run,x)

    def test_target_exposed_in_a_different_template(self):
        x = demo()
        t = x['training']
        t['expected'] += 1
        t['samples'].append(dict(example={**t['samples'][0]['example'],'template':'push','target':'cup'},count=1))
        self.assertEqual(run(x)['pairs']['target-switch']['status'],'candidate_was_supervised')

    def test_unknown_template_and_leaked_start(self):
        x = demo()
        ex = x['training']['samples'][0]['example']
        ex['template'] = 'push'
        self.assertEqual(run(x)['pairs']['target-switch']['status'],'control_not_supervised_for_template')
        ex['start'] = 'B'
        self.assertEqual(run(x)['pairs']['target-switch']['status'],'training_start')

    def test_duplicates_and_omissions(self):
        for patch in ({'id':'other'}, {'id':'other','start':'C'}):
            x = demo()
            x['requests'].append({**x['requests'][0],**patch})
            self.assertRaises(ValueError,run,x)
        x = demo()
        x['pairs'].append({**x['pairs'][0],'id':'alias'})
        self.assertRaises(ValueError,run,x)


class Legacy(unittest.TestCase):
    def setUp(self):
        self.fixture = old_test.ExposureProvenanceTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)

    def build(self,ledger,pairs):
        return old.build_audit(manifest_path=self.fixture.manifest,exposure_ledger=ledger,matched_pairs=pairs)

    def test_declarations_cannot_unlock(self):
        for mode in ('operator','unrelated','different-model','unknown-unseen','unbound'):
            ledger,pairs = self.fixture._ledger(),self.fixture._pairs()
            x = ledger['models'][0]['exposures']
            if mode=='operator':
                x.pop()
                x[0].update(scope='operator',entity_id='compression')
            if mode=='unrelated':
                pairs[0].update(seen_entity_id='coffee',unseen_entity_id='milk')
            if mode=='different-model':
                ledger['models'].append(dict(model_id='other',exposures=[x.pop()]))
            if mode=='unknown-unseen':
                x[1].update(status='unknown',verification='unknown')
            receipt = self.build(ledger,pairs)
            self.assertTrue(old.validate_audit(receipt))
            self.assertFalse(receipt['claims']['object_identity_unseen_claim_allowed'])
            self.assertEqual(receipt['exposure_ledger']['verified_records'],0)

    def test_placeholder_is_rejected(self):
        for code in ('0'*64,'xy'*32,''):
            ledger = self.fixture._ledger()
            ledger['models'][0]['exposures'][1]['evidence'][0]['sha256'] = code
            self.assertRaises(old.ExposureGateError,self.build,ledger,self.fixture._pairs())
            self.assertRaises(old.ExposureGateError,old.validate_matched_pairs,
                              [{**self.fixture._pairs()[0],'geometry_hash':code}])

    def test_contradiction_even_with_a_new_digest(self):
        receipt = self.build(None,None)
        for item in ('object','operator','score','status'):
            x = deepcopy(receipt)
            if item=='object': x['claims']['object_identity_unseen_claim_allowed'] = True
            if item=='operator': x['claims']['held_out_operator_claim_allowed'] = False
            if item=='score': x['model_scores'] = 1
            if item=='status': x['status'] = 'provenance_ready_but_no_architecture_claim'
            x.pop('audit_sha256')
            x['audit_sha256'] = old.digest(x)
            self.assertRaises(old.ExposureGateError,old.validate_audit,x)


if __name__=='__main__':
    unittest.main()
