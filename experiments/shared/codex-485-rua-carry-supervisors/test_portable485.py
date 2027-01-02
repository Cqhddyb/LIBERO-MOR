"""All measurements in the small example are invented, not evidence of an actor run."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import portable485 as bridge
from portable485 import portable as p
from test_read485 import make_submission
from read485 import panel, age, controls, compare, clock


def illustrative():
    actors = [p.digest('example '+x) for x in 'AB']
    pair = {}
    for d in (1,3):
        light = d==1
        point = dict(point=p.digest(['invented',d]), strict=[not light,not light,light])
        pair[str(d)] = point
        for v in p.VIEWS:
            point[v] = {}
            for w in p.WORDS:
                packet = p.digest(['illustration',d,v,w])
                answers = {}
                point[v][w] = answers
                for idx,key in enumerate(actors):
                    patch = bool(idx) and (not light if v=='fresh' else True)
                    value = patch if w=='less_than' else not patch
                    ns = 50_000_001 if idx and not light and w=='less_than' else 50_000_000
                    answers[key] = dict(packet=packet,value=value,ns=10_000_000,wait_ns=ns)
    return dict(version=p.VERSION,actors=actors,period_ns=50_000_000,grant_ticks=2,loss_ticks=[1,3],
                requests={p.digest('invented request'):pair})


class Portable(unittest.TestCase):
    def test_joint(self):
        doc = illustrative()
        card = p.compare(doc,p.digest(doc))
        self.assertEqual(card['requests'],1)
        self.assertEqual(card['handoffs'],2)
        x = card['comparisons']
        self.assertEqual(x['0']['fresh']['candidate_vs_reference']['all_four']['gained'],1)
        self.assertEqual(x['0']['old_vs_fresh']['candidate']['all_four']['lost'],1)
        self.assertEqual(x['1']['fresh']['candidate']['all_four'],1)
        self.assertEqual(x['observed']['fresh']['candidate']['all_four'],0)
        self.assertEqual(x['observed']['fresh']['candidate']['less_than']['reasons']['lost_opportunity'],1)
        self.assertEqual(x['2']['old']['candidate']['at_least']['writes'],0)
        self.assertIsNone(card['online_score'])

    def test_full_support(self):
        plan,jobs = panel.locked()
        points,first = controls()
        doc,turns = make_submission(plan,jobs,lambda j:j['pair']%2==1,50_000_001)
        second = panel.join(plan,jobs,turns)
        report = compare(doc['actor'],p.digest(doc),points,first,second)
        submission = bridge.ledger([age.q.ACTOR,doc['actor']],first,second,clock.load()[0])
        bridge.verify(report,submission)
        submission['requests'] = dict(reversed(list(submission['requests'].items())))
        bridge.verify(report,submission)

    def test_receipt_errors(self):
        for case in ('actor','seal','point','time','packet','question','missing','shape','ambiguous','extra','label'):
            doc = illustrative()
            actors = doc['actors']
            points, = doc['requests'].values()
            one = points['1']
            target = one['old']['at_least'][actors[0]]
            if case=='actor': actors[0] = actors[1]
            if case=='point': one['point'] = points['3']['point']
            if case=='time': target['ns'] = target['wait_ns']+1
            if case=='packet': target['packet'] = p.digest('different')
            if case=='question': one['old']['at_least'] = deepcopy(one['old']['less_than'])
            if case=='missing': del one['fresh']
            if case=='shape': one['strict'].pop()
            if case=='ambiguous': one['strict'][0] = None
            if case=='extra': doc['loss_ticks'].append(4)
            if case=='label': target['value'] = 0
            with self.subTest(case=case), self.assertRaises(ValueError):
                p.compare(doc,p.digest(None if case=='seal' else doc))
        with self.assertRaises(ValueError):
            p.unique([('a',1),('a',2)])


if __name__=='__main__':
    unittest.main()
