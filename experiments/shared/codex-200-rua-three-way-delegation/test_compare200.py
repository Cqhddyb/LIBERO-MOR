import unittest

import compare200 as c


class DelegationEffects(unittest.TestCase):
    def test_three_bound_projections(self):
        doc = c.check()
        self.assertEqual(c.sha(c.encode(doc)),'6ff4c8544a3d1bdc6c84c16f57519019d6349046452d5808426dc73412cc0ab9')
        self.assertEqual((doc['returns'],doc['new_physical_trials'],doc['full_48_score']),(46,0,None))
        v = doc['contrast']
        self.assertEqual((v['different_choice'],v['strict']['different_outcome'],v['strict']['changed_choice_only']),(11,4,7))
        for name,n,w,g,l,uses,balanced in [('hold_first',23,6,3,2,604,17),('same_first',24,7,3,1,504,17),
                                            ('switch_first',25,8,4,1,724,19)]:
            row = doc['menus'][name]
            x = row['all']['strict']
            self.assertEqual(x,row['all']['supported'])
            self.assertEqual((x['successes'],x['on_disagreements'],x['gains'],x['losses'],x['skill_calls']),
                             (n,w,g,l,uses))
            self.assertEqual(row['matched_origin']['strict']['successes'],balanced)

    def test_no_menu_repair(self):
        r = {'x':dict(source='b',hold=dict(strict=True,supported=False),a=dict(strict=False,supported=False),
                      b=dict(strict=True,supported=True))}
        choices = {k:{'x':v} for k,v in zip(c.ORDER,['hold','same','switch'],strict=True)}
        result = c.contrast(r,choices)
        self.assertEqual(result['strict']['by_menu_order']['110'],1)
        self.assertEqual(result['supported']['by_menu_order']['010'],1)
        choices['switch_first']['x'] = 'invalid'
        self.assertIsNone(c.contrast(r,choices))
        del choices['switch_first']
        self.assertRaises(ValueError,c.contrast,r,choices)
