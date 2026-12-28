import unittest
import link217 as link


class Attribution(unittest.TestCase):
    def test_measured(self):
        panel = link.verified()
        self.assertEqual(link.pin(panel),'5292e3b3a1cbcbe7a3d0c213ff3165aaeaf2633dfa825c9dc9614b9a65cf81ec')
        self.assertEqual(panel['additional_motion'],0)
        for name,r in panel['models'].items():
            self.assertEqual(r['unique_prompts'],96)
            stop = r['offline']['totals']['stop']
            self.assertEqual([stop[k] for k in ('lookups','not_offered','eligible','prior_violation')],
                             [256,56,200,160])
            self.assertEqual(stop['correct_lost'],23 if name=='2b' else 40)
            self.assertEqual(stop['correct_strict'],stop['correct_lost'])
            self.assertEqual(stop['correct_gained'],0)
            self.assertEqual(sum(r['delivery_order'].values()),24)

    def test_do_not_use_chosen_goal_as_judge(self):
        row = dict(opportunity=True,keep=dict(keep_strict=True,stop_strict=False),
                   flush=dict(keep_strict=False,stop_strict=True),drain=dict(stop_strict=False))
        for wanted,other in [('keep','stop'),('stop','keep')]:
            x = link.lookup(row,False,wanted,other)
            self.assertFalse(x['strict'])
            self.assertTrue(link.lookup(row,False,wanted,wanted)['strict'])
        x = link.lookup(row,False,'stop','keep')
        self.assertFalse(x['injected'])
        self.assertIsNone(link.lookup(row,False,'keep','stop')['injected'])

    def test_invalid_and_not_offered_are_distinct(self):
        a = link.lookup(dict(opportunity=True),False,'stop',None)
        b = link.lookup(dict(opportunity=False),True,'stop','stop')
        self.assertIsNone(a['strict'])
        self.assertIsNone(b['strict'])
        stat = link.counts([a,b],'stop')
        self.assertEqual([stat[k] for k in ('lookups','not_offered','eligible','unknown','legal')],[2,1,1,1,0])

    def test_intent_breakdown(self):
        for name,expected in [('2b',(36,25)),('8b',(26,48))]:
            rows = [r for part in link.card.PARTS for r in link.api.decisions(link.api.panel(part),
                    link.card.read(link.card.HERE/(part+'.json'))[name]['answers'])]
            counts = link.api.by_intent(rows)
            self.assertEqual(tuple(counts['all'][k]['correct'] for k in ('keep','stop')),expected)
        rows = [dict(mode='literal',intent='keep',selected=None)]
        self.assertEqual(link.api.by_intent(rows)['literal']['keep'],
                         dict(requested=1,correct=0,invalid=1,keep=0,stop=0))

    def test_losses_and_gains(self):
        row = dict(opportunity=True,flush=dict(stop_strict=True),drain=dict(stop_strict=False))
        a = link.lookup(row,False,'stop','stop')
        b = link.lookup(dict(row,flush=row['drain'],drain=row['flush']),False,'stop','stop')
        x = link.counts([a,b],'stop')
        self.assertEqual([x[k] for k in ('correct_lost','correct_gained')],[1,1])


if __name__=='__main__':
    unittest.main()
