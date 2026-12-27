from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_atlas_articulation as art
import vla_diag_atlas_fixture_metrics as metrics

PAIR = ('open_top','on')


def judge(seq,action=PAIR):
    return metrics.temporal(PAIR,action,seq,horizon=len(seq))


class FixtureEvents(unittest.TestCase):
    def test_same_endpoint_different_order(self):
        seq = '1'*3+'3'*10
        a,b = judge(seq),judge(seq,PAIR[::-1])
        self.assertTrue(a['terminal'] and b['terminal'])
        self.assertTrue(a['requested_sequence'])
        self.assertFalse(b['requested_sequence'])
        self.assertEqual((a['order'],b['order']),('in_order','reversed'))
        self.assertEqual(a['first_stable'],{'open_top':3,'on':6})
        self.assertEqual(judge('11'+'3'*10)['order'],'in_order')
        self.assertEqual(judge('110'+'3'*10)['order'],'simultaneous')
        self.assertFalse(judge('3'*10)['requested_sequence'])

    def test_lost_and_missing(self):
        self.assertTrue(judge('3'*10+'0')['held_then_lost'])
        self.assertFalse(judge('3'*9+'0')['held_then_lost'])
        self.assertEqual(judge('1'*10)['order'],'missing')
        self.assertTrue(judge('1'*10,PAIR[:1])['requested_sequence'])
        self.assertFalse(judge('1'*10,PAIR[1:])['requested_sequence'])
        self.assertRaises(ValueError,judge,'4'*10)
        self.assertRaises(ValueError,judge,'3'*9)
        self.assertRaises(ValueError,judge,'1'*10,('close_top',))

    def test_randomized_numeric_crosscheck(self):
        rng = random.Random(145)
        initial = [.001,.001,.001,-.01]
        s = next(x for x in art.starts() if PAIR in x.programs())
        for _ in range(100):
            path = [[rng.choice([-.14,-.15,0.,.01]),0.,0.,rng.choice([-.01,0.,.5,.9])] for _ in range(51)]
            seq = ''.join(str(int(q[0]<-.14)+2*int(q[3]>=.5)) for q in path)
            for actions in (PAIR,PAIR[::-1],PAIR[:1],PAIR[1:]):
                expected = art.score(s,actions,initial,path,horizon=len(path))
                for k,v in judge(seq,actions).items():
                    self.assertEqual(expected[k],v)

    def test_contact_and_excursion_are_distinct(self):
        e = dict(truth='1'*13,contact='0'*10+'8gg',unrequested=dict(middle=.01,bottom=.011,knob=.1),
                 max_mm=10.,max_deg=10.)
        result = metrics.score(PAIR,PAIR[:1],e,horizon=13)
        self.assertEqual(result['task']['disturbed'],['bottom'])
        self.assertEqual(result['contacts']['knob'],dict(first=11,ticks=1,longest=1))
        self.assertEqual(result['contacts']['top']['ticks'],0)
        self.assertTrue(result['bystander_minimal'])
        for change in [dict(max_mm=10.01),dict(max_deg=10.01),dict(contact='0'*10+'ggg')]:
            self.assertFalse(metrics.score(PAIR,PAIR[:1],dict(e,**change),horizon=13)['bystander_minimal'])
        for change in [dict(contact='0'*12),dict(contact='w'*13),dict(unrequested={}),dict(max_mm=float('nan'))]:
            self.assertRaises(ValueError,metrics.score,PAIR,PAIR[:1],dict(e,**change),horizon=13)


if __name__=='__main__':
    unittest.main()
