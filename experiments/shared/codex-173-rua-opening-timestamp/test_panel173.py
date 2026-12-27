import unittest

from exam173 import MODELS, PIN, cli, panel as p, reused, session


class Stamped(unittest.TestCase):
    def test_ledger(self):
        spec,_ = p.frozen()
        pilot,rest,old = [set(spec[k]) for k in ('pilot','rest','reused')]
        self.assertEqual([len(s) for s in (pilot,rest,old,pilot|rest|old)],[7,133,60,200])
        self.assertEqual(set(session.keys('all')),pilot|rest|old)
        for m in MODELS:
            self.assertEqual(set(reused()[0][m]),old)

    def test_only_tick_changes(self):
        spec,words = p.frozen()
        for row in spec['cells']:
            ids = row['refs']
            for tick in (220,240):
                k,v = ids[f'unknown_{tick}'],ids[f'tagged_{tick}']
                self.assertEqual(words[k].replace('Sample tick: unknown',f'Sample tick: {tick}'),words[v])
                self.assertNotIn('Current gripper opening:',words[v])
                self.assertEqual(spec['inputs'][k]['rgb'],spec['inputs'][v]['rgb'])
            self.assertEqual(ids['unknown_220']==ids['unknown_240'],bool(row['index']%2))
            if row['index']%2:
                self.assertEqual(words[ids['tagged_220']].replace('Sample tick: 220','Sample tick: 240'),
                                 words[ids['tagged_240']])
        for tick in (240.0,219,241,None):
            with self.assertRaises(ValueError): p.render('Current gripper opening: 0.500',dict(tick=tick,opening=.5),True)
        with self.assertRaises(ValueError): p.render('Current gripper opening: 0.600',dict(tick=240,opening=.5),True)

    def test_choice_and_abstention_are_not_movement(self):
        for word in ('RETRY','RETRACT','INVALID'):
            data = dict(version=p.VERSION,roster=PIN,answers=dict.fromkeys(session.keys('all'),word))
            result = cli.score(data,session)
            self.assertEqual(result['new_physical_episodes'],0)
            for row in result['transfer']['arms'].values():
                self.assertEqual(row['appropriate_both'],p.fraction(0,16))
                self.assertEqual(row['blocked']['strict']['d'],0 if word=='INVALID' else 16)
            data['answers'].popitem()
            with self.assertRaises(ValueError): cli.score(data,session)

    def test_gain_loss_and_shared_opening(self):
        spec,_ = p.frozen()
        answers = dict.fromkeys(spec['inputs'],'RETRACT')
        for i,row in enumerate(spec['cells']):
            if i%2: answers[row['refs']['tagged_220']]='RETRY'
        c = p.score(answers)['transfer']['comparisons']
        self.assertEqual(c['unknown_220_to_tagged_220']['gained'],16)
        self.assertEqual(c['tagged_240_to_tagged_220']['blocked']['equal_numeric'],p.fraction(16,16))
        self.assertEqual(c['unknown_240_to_unknown_220']['blocked']['answers_changed'],p.fraction(0,0))
