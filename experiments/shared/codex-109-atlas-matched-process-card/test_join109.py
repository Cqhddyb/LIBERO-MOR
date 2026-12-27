import unittest

import join109 as data
from join109 import panel as p


def observation(success):
    x = dict.fromkeys(p.EVENTS,False)
    x.update(touch=True,grasp=True,ever_strict=True,strict=success,tolerant=success,
             strict20_if_followed=None,endpoint_loss_if_reached=not success)
    return x


class Panel(unittest.TestCase):
    def setUp(self):
        self.plan = dict(identity='example',schema=p.VERSION,axes=['camera','push'],starts=[
            dict(task='a',start='1',keys=dict(clean='c1',camera='i1',push='p1')),
            dict(task='b',start='1',keys=dict(clean='c2',camera='i2',push='p2'))])
        self.rows = [data.record(key,s['keys']['clean'],axis,observation((axis=='clean')==(s['task']=='a')))
                     for s in self.plan['starts'] for axis,key in s['keys'].items()]

    def test_overlap(self):
        result = p.score(self.plan,p.digest(self.plan),self.rows[::-1])
        self.assertEqual(result['intersection']['strict']['loss_events'],2)
        self.assertEqual(result['intersection']['strict']['distinct_losses'],1)
        self.assertEqual(result['intersection']['strict']['distinct_gains'],1)
        self.assertEqual(result['by_axis']['push']['events']['strict']['n'],1)
        self.assertEqual(result['by_axis']['push']['comparisons']['strict']['lost'],1)
        self.assertIsNone(result['by_axis']['push']['events']['strict20_if_followed']['rate'])

    def test_missing_data(self):
        for status in ('NC','invalid','not_run'):
            rows = self.rows.copy()
            rows[1] = dict(rows[1],status=status,events=None)
            result = p.score(self.plan,p.digest(self.plan),rows)
            self.assertEqual(result['common_starts'],1)
            self.assertEqual(result['by_axis']['camera']['matched'],1)
            self.assertIsNone(result['intersection']['strict']['retained_all_given_clean']['rate'])

    def test_fail_closed(self):
        for changes in [dict(key='c2'),dict(reference='c2'),dict(axis='push'),dict(status='NC'),
                        dict(events=dict(observation(True),endpoint_loss_if_reached=True))]:
            with self.assertRaises(ValueError):
                p.score(self.plan,p.digest(self.plan),[dict(self.rows[0],**changes)]+self.rows[1:])
        with self.assertRaises(ValueError):
            p.score(self.plan,'unregistered',self.rows)
        with self.assertRaises(ValueError):
            p.score(self.plan,p.digest(self.plan),self.rows[:-1])

    def test_pinned_schedule(self):
        plan = data.plan()
        self.assertEqual(p.digest(plan),data.PIN)
        self.assertEqual(len({x for r in plan['starts'] for x in r['keys'].values()}),160)

class Published(unittest.TestCase):
    def test_public_matrix(self):
        result = data.check()
        full = result['all']
        self.assertEqual(result['additional_trials'],0)
        self.assertEqual(result['totals']['episodes'],200)
        self.assertEqual(full['expected_rows'],160)
        self.assertEqual(full['common_starts'],20)
        self.assertEqual(result['other_starts']['common_starts'],16)
        self.assertEqual(full['by_axis']['clean']['events']['strict'],full['by_axis']['external']['events']['strict'])
        self.assertNotEqual(full['by_axis']['clean']['strict_by_task'],full['by_axis']['external']['strict_by_task'])
        self.assertEqual(full['intersection']['strict']['distinct_losses'],2)
        self.assertEqual(full['intersection']['strict']['loss_events'],5)
