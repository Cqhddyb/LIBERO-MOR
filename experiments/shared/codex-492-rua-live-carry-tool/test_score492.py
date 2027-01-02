from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score492 as score
from audit492 import recount


def point(start,loss,positive,orig,patch,live,shadow,delay):
    return dict(index=start,role=0,lost=loss,positive=positive,hand_um=10000,target=dict(um=20000,reached=False),
                remaining=score.tool.remaining(delay),answer=dict(live=live,shadow=shadow),
                choices={'continue':False,'patch':True,'eef':True,'live':live!=positive,'shadow':shadow!=positive},
                paths=[dict.fromkeys(score.GRADES,v) for v in (orig,patch)],
                ns=dict(wall=5000000000,sim=14000000000,handback=delay,camera=300,live_roundtrip=240,
                        live_generation=200,shadow_generation=120,shadow_roundtrip=18000000000))


def fixture():
    return [point(1,2,True,True,False,False,True,350000000),
            point(1,9,True,False,True,False,True,350000001),
            point(2,2,False,False,False,True,False,100000000),
            point(2,9,False,True,True,True,False,100000000)]


class Checks(unittest.TestCase):
    def test_rescue_does_not_cancel_harm(self):
        rows = fixture()
        result = score.summary(rows)
        recount(rows,result)
        live = result['modes']['live']['strict']
        self.assertEqual((live['no'],live['chosen'],live['rescue'],live['harm']),(2,2,1,1))
        self.assertEqual((live['rescuable'],live['vulnerable'],live['both'],live['neither']),(1,1,1,1))
        self.assertEqual(result['selectors']['add_tool'],dict(changed=4,better=1,worse=1,same=2))

    def test_same_score_wrong_condition(self):
        rows = fixture()
        result = score.summary(rows)
        result['modes']['live']['strict']['by_loss'].reverse()
        with self.assertRaises(ValueError):
            recount(rows,result)

    def test_broken_dose_or_wording(self):
        x = fixture()
        for y in [x[:3],x[:2]*2,x[::-1]]:
            with self.assertRaises(ValueError):
                score.summary(y)
        x[1]['positive'] = False
        with self.assertRaises(ValueError):
            score.summary(x)

    def test_clocks_are_nested(self):
        rows = fixture()
        result = score.summary(rows)
        self.assertEqual(result['clocks']['handback_writable'],3)
        self.assertEqual(result['clocks']['requested_after_expiry'],1)
        self.assertEqual(result['clocks']['wall_minus_sim_ns'],-36000000000)
        self.assertIsNone(result['pace_success'])
        rows[0]['ns']['live_roundtrip'] = 350000001
        with self.assertRaises(ValueError):
            score.summary(rows)

    def test_rule_may_not_change_choice(self):
        rows = fixture()
        rows[0]['answer']['live'] = True
        with self.assertRaises(ValueError):
            recount(rows,score.summary(rows))


if __name__ == '__main__':
    unittest.main()
