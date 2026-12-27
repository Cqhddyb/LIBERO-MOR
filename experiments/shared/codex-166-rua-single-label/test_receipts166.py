from copy import deepcopy
import unittest

import card166 as c


class Published(unittest.TestCase):
    def test_sessions_are_not_interchangeable(self):
        pilot,_=c.load()
        bad=deepcopy(pilot)
        bad['2b']['calls'][0]['input_tokens']+=1
        with self.assertRaises(ValueError):
            c.x.pilots(bad)
        with self.assertRaises(ValueError):
            c.x.old.pilots(pilot)

    def test_name_only_by_order(self):
        a,b=c.load()
        forms=c.panel.frozen()[0]['inputs']
        for m in c.x.MODELS:
            rows=[(forms[r['question']],r['word']) for r in a[m]['rows']+b[m]['rows']]
            pairs=[(i['first'],w) for i,w in rows if i['group']>=4 and i['mode']=='name']
            self.assertEqual(len(pairs),64)
            if m=='8b':
                self.assertTrue(all(w=='RETRACT' for _,w in pairs))
            else:
                self.assertEqual(pairs.count(('direct','INVALID')),32)
                self.assertEqual(pairs.count(('delegate','RETRY')),31)
                self.assertEqual(pairs.count(('delegate','RETRACT')),1)

    def test_every_pair_and_marginal(self):
        report=c.check()
        before=c.card164.check()
        for m,d in report['results'].items():
            self.assertEqual((d['questions'],d['new_physical_trials']),(160,0))
            for split,n in [('dev',16),('transfer',64)]:
                for mode,item in d['mixed_to_single'][split].items():
                    a,b=before['results'][m][split][mode],d[split][mode]
                    r=item['all']
                    self.assertLessEqual(r['action_changed'],r['legal']['both'])
                    for label,metric in [('legal',lambda y:n-y['buttons']['INVALID']),
                                         ('correct',lambda y:y['single']['n'])]:
                        x=r[label]
                        self.assertEqual(sum(x.values()),n)
                        self.assertEqual((x['both']+x['lost'],x['both']+x['gained']),(metric(a),metric(b)))
                        for k,v in x.items():
                            self.assertEqual(v,item['release'][label][k]+item['retain'][label][k])
