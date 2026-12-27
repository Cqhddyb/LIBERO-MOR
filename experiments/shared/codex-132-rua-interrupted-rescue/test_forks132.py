"""Counterfactual controls: no imported controller outcomes from a different goal."""
import unittest
from copy import deepcopy
from unittest.mock import patch

import card132 as c
from card132 import Choice, Result, frozen, run

YES = Result(True,True,False)
NO = Result(False,False,False)


def fixture():
    rows,pins = [],{}
    for i,case in enumerate(run.room.PLAN):
        action = 'RETRACT'
        p = dict(requested='b'*64, changed=list(range(221,241)) if case.fault else [],
                 prefixes={str(k):[str(i),str(i)] for k in (140,220,240)},states='c'*64,commands='d'*64,
                 held=[],grip_blocks=[1]*14,target_mask=0)
        ds = [dict(reply=dict(choice=x)) for x in ('PUDDING','PLATE',action,'FAILED')]
        rows.append(dict(row=dict(key=case.key,init=case.init,goal=case.goal,fault=case.fault,
                                  online=dict(decisions=ds),physical=p)))
        if case.fault:
            pins[case.key] = dict(requested=p['requested'],prefix='a'*64)
    return rows,pins


def schedule(rows,pins):
    with patch.object(frozen.parent.host.old.parent.release_forks,'reason',return_value='test'):
        return frozen.build('e'*64,rows,pins)


class Forks(unittest.TestCase):
    def test_opposite_not_oracle(self):
        cases = [Choice(YES,NO,'delegate',NO),Choice(NO,NO,'direct',NO),
                 Choice(YES,YES,'direct',YES),Choice(YES,NO,'invalid',NO)]
        doc = c.effects(cases)
        self.assertEqual(doc['alternative_rescues_per_failure'],dict(n=1,d=3,rate=1/3))
        self.assertEqual(doc['invalid_but_option_passes'],1)
        self.assertEqual(doc['results']['observed']['strict']['n'],1)
        self.assertIsNone(c.effects([cases[2]])['alternative_rescues_per_failure']['rate'])

    def test_missing_not_scored(self):
        rows,pins = fixture()
        rows[1]['row']['online']['decisions'][0]['reply']['choice'] = 'INVALID'
        rows[1]['row']['physical']['changed'] = []
        spec = schedule(rows,pins)
        self.assertEqual(spec['conditions'][0]['excluded'],'invalid_route')
        self.assertEqual(len(spec['cells']),38)
        self.assertEqual(len(spec['jobs']),19)

    def test_distinct_goals_share_only_execution(self):
        rows,pins = fixture()
        rows[3]['row']['physical'] = deepcopy(rows[1]['row']['physical'])
        spec = schedule(rows,pins)
        self.assertEqual(len(spec['jobs']),19)
        self.assertEqual(len(spec['cells']),40)
        self.assertEqual(spec['jobs'][0]['goals'],['ap','ar'])
        self.assertEqual(len([v for v in spec['cells'].values() if v['origin']=='factual']),20)

    def test_rejudge_existing_motion(self):
        rows,pins = fixture()
        rows[3]['row']['physical'] = deepcopy(rows[1]['row']['physical'])
        rows[3]['row']['online']['decisions'][2]['reply']['choice'] = 'RETRY'
        spec = schedule(rows,pins)
        self.assertEqual(sum(j['reuse'] is not None for j in spec['jobs']),2)
        self.assertEqual(spec['jobs'][0]['reuse'],rows[3]['row']['key'])
        self.assertEqual(spec['jobs'][1]['reuse'],rows[1]['row']['key'])

    def test_bad_parent_pin_or_normal_branch(self):
        rows,pins = fixture()
        pins[rows[1]['row']['key']]['requested'] = 'a'*64
        with self.assertRaises(ValueError):
            schedule(rows,pins)
        with self.assertRaises(ValueError):
            run.key({'fault':False},'direct')

    def test_changes_in_source_or_suffix(self):
        rows,pins = fixture()
        jobs = schedule(rows,pins)['jobs']
        src = jobs[0]['source']
        self.assertNotEqual(run.key(src,'direct'),run.key(src,'delegate'))
        self.assertNotEqual(run.key(src,'direct'),run.key(dict(src,requested_prefix='c'*64),'direct'))
        same = dict(src,requested='c'*64,key='changed_factual_suffix')
        self.assertEqual(run.key(src,'delegate'),run.key(same,'delegate'))


class Evidence(unittest.TestCase):
    def test_physical_joins(self):
        card = c.check()
        self.assertEqual((card['cells'],card['new_suffixes'],card['rejudged_tapes'],card['replays']), (40,10,8,18))
        self.assertEqual(card['new_autonomous_episodes'],0)
        rows = card['panels']['transfer']['cases']
        self.assertEqual(sum(not r['observed'] and r['direct'] for r in rows),5)
        missed = [r for r in rows if not (r['direct'] or r['delegate'])]
        self.assertEqual(len(missed),6)
        self.assertTrue(all(r['first_two'][0]!=run.live.wire.OPTIONS[0]['ab'.index(r['goal'][0])] for r in missed))

    def test_pilot_cannot_change_target_state(self):
        spec,_ = frozen.checked()
        item = c.json.loads(c.gzip.decompress((c.HERE/'branches.json.gz').read_bytes()))['branches'][0]
        self.assertEqual(c.sha(c.encode(item)+b'\n'),'4ce67722fd1fccb5a54f17231e17ce64471a78e260bc9568a73c00c295f42a47')
        item['primary']['outcomes']['ap']['target_mask'] = 0
        item['replay'] = c.sha(c.encode(item['primary']))
        with self.assertRaisesRegex(ValueError,'different opportunity'):
            c.verify_item(spec['jobs'][0],item)


if __name__=='__main__':
    unittest.main()
