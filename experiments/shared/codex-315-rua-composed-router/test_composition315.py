"""Synthetic signals only. No prior participant or simulator required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_composed_router as api


def encoded(bit):
    return dict(direct='true' if bit else 'false',reverse='false' if bit else 'true')


def square():
    locations,questions,refs = {},{},[]
    for i,b in enumerate(api.switch.GOALS):
        for j,g in enumerate(api.switch.GOALS):
            ready = i==j
            q = dict(slot=0,goal=g,initial=b,reset=0,prompts=g,rgb=[i,'wrist'],prefix=b,handback=i)
            def verdict(value):
                return dict(start='ready' if ready else 'wrong_bin',**dict.fromkeys(api.switch.OUTCOMES,value))
            paths = dict(keep=verdict(ready),regrasp_a=verdict(False),reroute_b=verdict(False),both=verdict(not ready))
            x = api.switch.reference(q,paths)
            refs.append(x)
            locations[x['images']] = encoded(i)
            questions[x['images'],x['text']] = dict(intent=encoded(j),mismatch=encoded(True),retry=encoded(False))
    return locations,questions,refs


def get(panel,rule='composed',m='witnessed'):
    return api.summarize(*panel)['rules'][rule]['outcomes'][m]


class Composed(unittest.TestCase):
    def test_perfect_and_two_constant_controls(self):
        panel = square()
        for rule,n in [('composed',2),('retry',0),('mismatch',0)]:
            for metric in api.switch.OUTCOMES:
                result = get(panel,rule,metric)
                for axis in api.AXES:
                    x = result[axis]
                    self.assertEqual((x['pairs'],x['required'],x['both_codes']),(2,2,n))
                    for code in api.probe.CODES:
                        self.assertEqual(x[code]['correct_switch'],n)
                        self.assertEqual(x[code]['rate'],n/2)
        self.assertIsNone(api.summarize(*panel)['live_score'])

    def test_constant_location_can_respond_to_goal_but_not_image(self):
        loc,q,r = square()
        for k in loc:
            loc[k] = encoded(False)
        y = get((loc,q,r))
        self.assertEqual(y['fixed_instruction']['both_codes'],0)
        self.assertEqual(y['fixed_images']['both_codes'],1)

    def test_no_answer_is_not_a_wait(self):
        panel = square()
        next(iter(panel[0].values()))['direct'] = 'INVALID'
        x = get(panel)
        d = x['totals']['direct']
        self.assertEqual((d['invalid'],d['lost_to_tie'],d['matched']),(2,1,2))
        self.assertEqual(x['fixed_instruction']['both_codes'],0)
        self.assertEqual(x['fixed_images']['both_codes'],1)
        self.assertEqual(x['fixed_instruction']['reverse']['correct_switch'],2)
        self.assertEqual(get(panel,'retry')['totals']['direct']['invalid'],0)

    def test_different_successes_do_not_overlap(self):
        panel = square()
        answers = list(panel[1].values())
        answers[0]['intent']['direct'] = 'INVALID'
        answers[1]['intent']['reverse'] = 'INVALID'
        y = get(panel)['fixed_instruction']
        self.assertEqual([y[c]['correct_switch'] for c in api.probe.CODES],[1,1])
        self.assertEqual(y['both_codes'],0)

    def test_both_wrong_is_not_grounding(self):
        panel = square()
        for pair in [*panel[0].values(),*(d['intent'] for d in panel[1].values())]:
            pair['direct'],pair['reverse'] = pair['reverse'],pair['direct']
        card = api.summarize(*panel)
        self.assertEqual(card['composition_errors']['reverse']['both_wrong'],4)
        self.assertEqual(get(panel)['fixed_instruction']['both_codes'],2)

    def test_controls_not_answers_define_eligibility(self):
        panel = square()
        for x in panel[-1]:
            x['paths']['strict'] = 'either'
        side = get(panel,'retry','strict')['fixed_instruction']
        self.assertEqual((side['required'],side['direct']['matched_both']),(0,2))
        self.assertIsNone(side['direct']['rate'])
        self.assertEqual(get(panel)['fixed_instruction']['required'],2)

    def test_unconfirmed_kept(self):
        panel = square()
        for x in panel[-1][:2]:
            x['start'] = 'unconfirmed'
        self.assertEqual(get(panel)['totals']['direct']['positions'],4)
        self.assertEqual(get(panel)['fixed_instruction']['required'],0)
        self.assertEqual(api.summarize(*panel)['composition_errors']['direct']['unknown'],2)

    def test_no_side_information_or_imputation(self):
        a = next(iter(square()[1].values()))
        for change in [dict(truth=True),dict(paths={}),dict(retry={'direct':'false'}),dict(mismatch=encoded(0)|{'direct':'1'})]:
            self.assertRaises(ValueError,api.decide,encoded(False),a|change)

    def test_misalignment_and_partial_square_rejected(self):
        panel = square()
        for k,v in [('images','other'),('prefix','other'),('text','other'),('goal','other'),('start','wrong_bin')]:
            broken = deepcopy(panel)
            broken[-1][0][k] = v
            self.assertRaises(ValueError,api.summarize,*broken)
        for i in [0,1,2]:
            broken = deepcopy(panel)
            (broken[i].pop() if i==2 else broken[i].popitem())
            self.assertRaises(ValueError,api.summarize,*broken)
        self.assertEqual(get(panel),get((panel[0],panel[1],panel[2][::-1])))


if __name__=='__main__':
    unittest.main()
