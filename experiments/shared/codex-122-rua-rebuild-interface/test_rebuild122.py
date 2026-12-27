import unittest

import rebuild122 as build


class Reconstruction(unittest.TestCase):
    def test_frozen_scope(self):
        states,spec,cases = build.source()
        self.assertEqual([c.init for c in cases],[1,1,0,0,0,0])
        self.assertEqual([s['parent'] for s in states],[c.key for c in cases])
        for i in range(6):
            jobs = [j for j in spec['jobs'] if j['index']==i]
            self.assertEqual({j['query'] for j in jobs},{states[i]['query']})
            self.assertEqual(len(jobs),4)

    def test_no_substitute_frame(self):
        _,exam,_ = build.source()
        with self.assertRaises(ValueError):
            build.question(exam['jobs'][0],build.wire.synthetic(2))

    def test_both_skill_grants_and_matching_physics(self):
        state = build.source()[0][0]
        events = [dict(start=a,limit=b,end=b,reason='completed',remaining=280-b,returned=True,can_act=True)
                  for a,b in ((0,140),(140,240))]
        data = dict(prefix=state['jobs']['direct']['proof']['prefix'],target_mask=3,grants=events,captures=6,requests=6)
        build.control_check(state,data)
        for key,bad in [('captures',4),('prefix',data['prefix'][::-1]),('target_mask',2),('grants',events[:1])]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                build.control_check(state,dict(data,**{key:bad}))
