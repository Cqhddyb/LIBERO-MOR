import json
import unittest

import card230 as card
from plan230 import validate


class Results(unittest.TestCase):
    def test_both_public_reconstructions(self):
        for part,n in [('pilot',8),('transfer',32)]:
            c = card.verify(part)
            self.assertEqual(c['run'],validate(part,card.load(card.HERE,part)))
            self.assertEqual(c['matched'],n)
            self.assertLessEqual(c['early'],3*n//4)
            self.assertLessEqual(c['any_early'],c['early'])
            self.assertEqual(c['totals']['returns']*20+c['totals']['direct_ticks'],n*280)
            times = c['clocks']['ready']
            stages = ['waiting_to_ready','ready_to_submitted','submitted_to_returned','returned_to_sent','sent_to_resumed']
            self.assertEqual(sum(times[k]['total_ns'] for k in stages),times['waiting_to_resumed']['total_ns'])

    def test_strictly_before(self):
        rows = [dict(ns=dict(start=0,finish=100,waiting=t,resumed=t+2)) for t in (1,2,3,4)]
        self.assertEqual(card.overlap(rows),dict(early=[0],active_overlap_ns=100))
        rows[3]['ns'].update(start=120,waiting=122,resumed=124,finish=140)
        self.assertEqual(card.overlap(rows),dict(early=[0,1,2],active_overlap_ns=0))

    def test_damaged(self):
        old = card.load(card.BEFORE,'pilot')
        plan = json.loads((card.HERE/'plan.json').read_bytes())
        for fn in (lambda r:r['trace']['views'][2]['rgb'].reverse(),
                   lambda r:r.update(episode=old['waves'][0]['serial'][0]['episode']),
                   lambda r:r['ns'].update(returned=r['ns']['sent'])):
            run = card.load(card.HERE,'pilot')
            fn(run['waves'][0]['rows'][0])
            with self.assertRaises(ValueError):
                card.summarize('pilot',run,old,plan)
            with self.assertRaises(ValueError):
                validate('pilot',run)
