"""Small artificial squares; no participant archives, model or simulator needed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_switch_test as sw


def square(mode='responsive',flexible=False):
    refs,rows = [],[]
    for initial in sw.GOALS:
        for goal in sw.GOALS:
            ready = initial==goal
            state = 'ready' if ready else 'wrong_bin'
            q = dict(slot=0,goal=goal,initial=initial,reset='r',prompts=[goal],rgb=[initial,'wrist'],
                     prefix=initial,handback=initial)
            def result(hit):
                return dict(start=state,**dict.fromkeys(sw.OUTCOMES,hit))
            arms = dict(keep=result(ready),regrasp_a=result(False),reroute_b=result(False),both=result(not ready))
            if flexible and ready:
                arms['regrasp_a']['strict'] = True
            refs.append(sw.reference(q,arms))
            retry = not ready if mode=='responsive' else mode=='retry'
            actual = arms[('regrasp_a' if ready else 'both') if retry else ('keep' if ready else 'reroute_b')]
            rows.append(dict(slot=0,goal=goal,initial=initial,first='true' if retry else 'false',
                             second_ok=True,second_invalid=False,**{m:actual[m] for m in sw.OUTCOMES}))
    return refs,rows


class Switch(unittest.TestCase):
    def test_correct_actions_and_routes(self):
        card = sw.summarize(*square())
        for m in sw.OUTCOMES:
            for axis in ('fixed_instruction','fixed_images'):
                row = card['outcomes'][m][axis]
                self.assertEqual(row['pairs'],2)
                self.assertEqual(row['required']['n'],2)
                self.assertEqual(set(row['required']['counts'].values()),{2})

    def test_two_constant_actions_each_fail_the_pair(self):
        matched = sw.summarize(*square())
        for mode in ('wait','retry'):
            card = sw.summarize(*square(mode))
            self.assertEqual(card['controls'],matched['controls'])
            row = card['outcomes']['strict']['fixed_instruction']['required']
            self.assertEqual(row['counts']['both_choices'],0)
            self.assertEqual(row['counts']['both_routes'],2)
            self.assertEqual(row['counts']['retry_on_wrong'],2 if mode=='retry' else 0)
            self.assertEqual(row['counts']['wait_on_ready'],0 if mode=='retry' else 2)

    def test_task_success_without_switch_is_not_credit(self):
        card = sw.summarize(*square('retry',True))
        row = card['outcomes']['strict']['fixed_instruction']
        self.assertEqual(row['both_finished'],2)
        self.assertEqual(row['groups']['other_feasible']['n'],2)
        self.assertEqual(row['required']['n'],0)
        self.assertIsNone(row['required']['rates']['both_choices'])
        self.assertIn('NA (no qualifying pair)',sw.render(dict(card,panel='demo')))
        self.assertEqual(card['outcomes']['witnessed']['fixed_images']['required']['n'],2)

    def test_abstaining_at_different_boundaries(self):
        refs,rows = square()
        for i in [0,1]:
            rows[i].update(second_ok=False,**dict.fromkeys(sw.OUTCOMES,False))
        rows[0]['first'] = 'INVALID'
        rows[1]['second_invalid'] = True
        card = sw.summarize(refs,rows)
        self.assertEqual((card['invalid_first'],card['invalid_second']),(1,1))
        r = card['outcomes']['strict']['fixed_instruction']['required']
        self.assertEqual((r['n'],r['counts']['both_choices'],r['counts']['both_routes']),(2,1,0))
        rows[0]['strict'] = True
        self.assertRaises(ValueError,sw.summarize,refs,rows)

    def test_routing_and_endpoint_are_not_proxies(self):
        refs,rows = square('retry')
        rows[0].update(second_ok=False,strict=True)
        r = sw.summarize(refs,rows)['outcomes']['strict']['fixed_images']['required']
        self.assertEqual(r['counts']['both_finished'],1)
        self.assertEqual(r['counts']['choices_routes_and_finishes'],0)
        rows[0]['second_ok'] = True
        self.assertRaises(ValueError,sw.summarize,refs,rows)

    def test_exclusions_and_ambiguous_states(self):
        refs,rows = square()
        refs[0]['paths']['strict'] = 'neither'
        rows[0]['strict'] = False
        refs[3]['start'] = 'unconfirmed'
        row = sw.summarize(refs,rows)['outcomes']['strict']['fixed_images']
        self.assertEqual(row['groups']['unresolved']['n'],1)
        self.assertEqual(row['groups']['missing_path']['n'],1)
        refs[0]['start'] = 'wrong_bin'
        self.assertEqual(sw.category(refs[0],refs[1],'strict'),'same_state')

    def test_arms_need_the_same_first_state(self):
        q = dict(goal='ap-br',initial='ar-bp')
        self.assertRaises(ValueError,sw.reference,q,{})
        arms = {k:dict(start='ready') for k in ('keep','reroute_b','regrasp_a','both')}
        arms['both']['start'] = 'wrong_bin'
        self.assertRaises(ValueError,sw.reference,q,arms)

    def test_refuse_malformed_or_incomplete_panel(self):
        refs,rows = square()
        self.assertRaises(ValueError,sw.summarize,refs[:-1],rows[:-1])
        self.assertRaises(ValueError,sw.summarize,refs,rows+rows[:1])
        self.assertRaises(ValueError,sw.verified,'selftest',[])
        for field in ('images','text','prefix'):
            self.assertRaises(ValueError,sw.summarize,[dict(refs[0],**{field:'different'})]+refs[1:],rows)


if __name__=='__main__':
    unittest.main()
