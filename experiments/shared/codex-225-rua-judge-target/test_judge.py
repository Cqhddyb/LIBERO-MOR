from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import ledger225 as ledger
from ledger225 import target as audit


def demo():
    plan = dict(panel='matched',horizon=30,atoms=['old','new'],trials=[
        dict(id=str(i),surface='plain',initial='old',final='new',interrupted=bool(i%2)) for i in range(3)])
    pin = audit.freeze(plan)
    records = []
    for t,strict,w,answer in zip(plan['trials'],[False,True,True],['0','3','1'],['DONE','FAILED',None],strict=True):
        tick = audit.bind(pin,t)
        row = dict(ticket=tick,goal='new',ticks=30,strict=strict,commands='a'*64,states='b'*64,
                   windows={'old':('0' if strict else '3')*10,'new':w*10})
        records.append(dict(ticket=tick,physical=row,replay=audit.digest(row),selected='old' if answer else None,
                            answer=answer,status='accepted' if answer else 'late'))
    return plan,pin,records


class TestJudge(unittest.TestCase):
    def test_non_nested_rules_and_rejection(self):
        doc = audit.score(*demo())
        d = doc['all']
        self.assertEqual((d['strict'],d['strict_without_support'],d['strict_without_reply']),(2,1,1))
        self.assertEqual(d['false_done'],audit.rate(1,1))
        self.assertEqual(d['missed'],audit.rate(1,2))
        self.assertEqual(d['initial']['proxy_only'],1)
        self.assertEqual(d['initial']['final_only'],1)
        self.assertEqual(d['selected']['unavailable'],1)
        self.assertEqual(d['selected']['proxy_only_among_false_done'],audit.rate(1,1))
        self.assertEqual(d['unaccepted']['late'],1)
        self.assertIsNone(doc['by_update']['keep']['missed']['rate'])
        self.assertIsNone(doc['by_arm']['blocked']['false_done']['rate'])

    def test_immutable_request_no_swapped_or_duplicated_rows(self):
        plan,pin,records = demo()
        for rows in (records[:-1],records[::-1],[records[0]]*3):
            self.assertRaises(ValueError,audit.score,plan,pin,rows)
        records[0]['physical'],records[1]['physical'] = records[1]['physical'],records[0]['physical']
        records[0]['replay'] = audit.digest(records[0]['physical'])
        self.assertRaises(ValueError,audit.score,plan,pin,records)
        plan['trials'][1]['initial'] = 'new'
        self.assertRaises(ValueError,audit.score,plan,pin,demo()[2])
        plan['trials'][1]['id'] = '0'
        self.assertRaises(ValueError,audit.freeze,plan)

    def test_reply_cannot_decide_physics(self):
        plan,pin,records = demo()
        a = audit.score(plan,pin,records)['all']
        records[0]['answer'] = 'FAILED'
        b = audit.score(plan,pin,records)['all']
        self.assertEqual(a['strict'],b['strict'])
        self.assertEqual(a['selected']['proxy_only'],b['selected']['proxy_only'])
        self.assertIsNone(b['false_done']['rate'])
        records[-1]['answer'] = 'DONE'
        self.assertRaises(ValueError,audit.score,plan,pin,records)

    def test_bad_window_and_substitute_goal_fail_closed(self):
        plan,pin,records = demo()
        for change in [dict(strict=True),dict(strict=0),dict(windows={'old':'3'*10}),dict(ticks=29),
                       dict(goal='old'),dict(states='wrong'),dict(windows={'old':'3'*10,'new':'2'*9})]:
            row = deepcopy(records)
            row[0]['physical'].update(change)
            row[0]['replay'] = audit.digest(row[0]['physical'])
            self.assertRaises(ValueError,audit.score,plan,pin,row)
        records[0]['physical']['commands'] = 'f'*64
        self.assertRaises(ValueError,audit.score,plan,pin,records)

    def test_no_valid_selection_or_answer(self):
        plan,pin,records = demo()
        for row in records:
            row.update(selected=None,status='invalid',answer=None)
        d = audit.score(plan,pin,records)['all']
        self.assertEqual(d['selected']['unavailable'],3)
        self.assertEqual(d['strict_without_reply'],2)
        self.assertIsNone(d['selected']['proxy_only_among_false_done']['rate'])
        self.assertIsNone(d['wrong_route']['rate'])
        self.assertIsNone(d['false_done']['rate'])

    def test_reject_ambiguous_json(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'example.json'
            path.write_bytes(b'{"initial":"x","initial":"y"}')
            self.assertRaises(ValueError,audit.read,path)

    def test_source_roster(self):
        doc = ledger.frozen()
        self.assertEqual(audit.digest(doc),'afcda4e99a82955feccd85bd7ed7e5e2ecd7b45948a9f92691a488fa3a8a6981')
        pins = {v['pin'] for panel in doc['panels'].values() for v in panel.values()}
        self.assertEqual(len(pins),4)

    def test_development_recount(self):
        actual = ledger.check('development')
        self.assertEqual(audit.digest(actual),ledger.PILOT)
        for k,n in [('living',4),('tray',8)]:
            self.assertEqual(actual[k]['by_update']['change']['initial']['final_only'],n)
            self.assertEqual(actual[k]['by_update']['keep']['initial']['final_only'],0)
            self.assertEqual(actual[k]['all']['selected']['proxy_only'],0)
