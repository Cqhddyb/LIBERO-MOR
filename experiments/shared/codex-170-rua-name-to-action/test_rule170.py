import unittest
from copy import deepcopy

import rule170 as rule
from rule170 import p, held


def oracle():
    """Synthetic upper bound only. Never placed in the submitted worker."""
    doc = held.control('INVALID')
    for r in p.frozen()[0]['rows']:
        for task in p.TASKS:
            for j,k in enumerate(r['refs'][task]):
                doc['answers'][k] = 'AB'[p.order(task, bool(j)).index(p.expected(r, task))]
    return doc


def transfer(doc):
    return rule.score(doc)['splits']['living_transfer']['rgb']


class RuleChecks(unittest.TestCase):
    def test_rules_see_only_predicted_object_and_request(self):
        a,b = p.OBJECTS
        self.assertEqual([rule.route(item, a) for item in (a,b,None)], ['direct','delegate',None])
        with self.assertRaises(ValueError):
            rule.route('A', b)

    def test_no_leak_from_correct_naming_to_actual_choices(self):
        doc = oracle()
        for r in p.frozen()[0]['rows']:
            for t in p.OBJECTS:
                for k in r['refs'][t]:
                    doc['answers'][k] = 'INVALID'
        data = transfer(doc)
        worker = data['by_name']['right']['worker']
        self.assertEqual(worker['unanswered'], 64)
        self.assertIsNone(worker['correct_if_answered']['rate'])
        self.assertEqual(data['overall']['consensus']['vs_worker']['gained'], 64)

    def test_positive_control_and_unpaired_states(self):
        score = rule.score(oracle())
        for split, (n, pairs) in p.SPLITS.items():
            s = score['splits'][split]['rgb']
            self.assertEqual(sum(v['worker']['correct']['d'] for v in s['layouts'].values()), n*4)
            for r in s['overall'].values():
                self.assertEqual(r['correct'], p.fraction(4*n, 4*n))
                self.assertEqual(r['full_pairs'], p.fraction(pairs, pairs))
            self.assertEqual(s['by_name']['right']['all_four'], p.fraction(n,n))
            self.assertEqual(score['splits'][split]['gray']['overall']['consensus']['coverage']['n'], 0)

    def test_fixed_letter_is_not_consensus(self):
        s = transfer(held.control('A'))
        self.assertEqual(s['by_name']['conflict']['states'], 16)
        self.assertEqual(s['overall']['worker']['correct']['n'], 32)
        c = s['overall']['consensus']
        self.assertEqual((c['unanswered'],c['wrong']), (64,0))
        self.assertEqual(c['vs_worker']['lost_to_abstention'], 32)
        for mode in ('first','second'):
            self.assertEqual(s['overall'][mode]['correct']['n'], 32)
            self.assertEqual(s['overall'][mode]['full_pairs']['n'], 0)

    def test_fixed_semantic_answer_is_not_paired_success(self):
        doc = oracle()
        for r in p.frozen()[0]['rows']:
            for k,word in zip(r['refs']['identify'], 'AB', strict=True):
                doc['answers'][k] = word
        s = transfer(doc)
        c = s['overall']['consensus']
        self.assertEqual((c['wrong'], c['unanswered'], c['full_pairs']['n']), (32,0,0))
        self.assertEqual(s['by_name']['wrong']['states'], 8)
        self.assertEqual(c['vs_worker']['lost'], 32)
        self.assertEqual(c['vs_worker']['lost_to_abstention'], 0)

    def test_single_invalid_name_abstains_without_oracle_fallback(self):
        doc = oracle()
        for r in p.frozen()[0]['rows']:
            doc['answers'][r['refs']['identify'][0]] = 'INVALID'
        s = transfer(doc)
        self.assertEqual(s['by_name']['invalid']['states'], 16)
        self.assertEqual(s['overall']['consensus']['vs_worker']['lost_to_abstention'], 64)
        self.assertEqual(s['overall']['first']['unanswered'], 64)
        self.assertEqual(s['overall']['second']['correct']['n'], 64)

    def test_distinguish_release_and_keep(self):
        doc = oracle()
        for r in p.frozen()[0]['rows']:
            for k in r['refs'][r['item']]:
                doc['answers'][k] = 'INVALID'
        g = transfer(doc)['by_name']['right']
        self.assertEqual(g['keep']['correct']['n'], 32)
        self.assertEqual(g['release']['unanswered'], 32)
        self.assertEqual(g['all_four']['n'], 0)

    def test_missing_or_foreign_packets_are_not_abstentions(self):
        doc = held.control('INVALID')
        for key in ('roster','version','answers'):
            d = deepcopy(doc)
            if key == 'answers':
                d['answers'].popitem()
            else:
                d[key] = 'other'
            with self.assertRaises(ValueError):
                rule.score(d)
