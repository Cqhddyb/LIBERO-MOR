"""Synthetic joins only. No archived participant or physics output is needed for these tests."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_interface_pair as pair


def request(i):
    j = i//2
    return dict(index=i,slot=i//4,goal=pair.GOALS[i%2],initial=pair.GOALS[j%2],objects=['x','y'],
                reset=i//4,prefix=f'command{j}',handback=f'end{j}',rgb=[f'front{j}',f'wrist{j}'])


def trial(i,retry='false',route='true'):
    q = request(i)
    first = dict(tick=280,rgb=q['rgb'],value=retry)
    ds = [first]
    returns = [dict(end=dict(state=q['handback']))]
    if retry!='INVALID':
        ds.append(dict(tick=560,rgb=[f'x{retry}',f'y{retry}'],value=route))
        returns.append(dict(end=dict(state=retry)))
    success = ((q['initial']!=q['goal'])==(retry=='true') and (q['goal'][-1]=='r')==(route=='true'))
    outcome = None if 'INVALID' in (retry,route) else dict.fromkeys(pair.OUTCOMES,success)
    reg = {k:q[k] for k in ('goal','initial','objects')}
    return dict(index=i,registration=dict(reg,state=f"start{q['slot']}"),physical=pair.pin([i,retry,route]),
                receipt=dict(decisions=ds,returns=returns,outcome=outcome))


def fixture():
    # One identical delivery, one different destination, one different retry, one refusal.
    right = [trial(0),trial(1,route='false'),trial(2,'true'),trial(3,'INVALID')]
    return [pair.match(request(i),trial(i),r) for i,r in enumerate(right)]


class Paired(unittest.TestCase):
    def test_strata_and_effects(self):
        tab = pair.summarize(fixture())
        self.assertEqual({k:v['strict']['n'] for k,v in tab['by_decision'].items()},dict.fromkeys(pair.SPLITS,1))
        self.assertEqual(tab['shared_second'],dict(n=2,different_replies=1))
        self.assertEqual(tab['post_divergence_second'],dict(n=1,different_replies=0))
        self.assertEqual(tab['second_missing'],1)
        self.assertEqual(tab['total']['strict'],dict(n=4,both=1,left_only=0,right_only=1,neither=2,delta=1))
        self.assertEqual(tab['by_instruction']['strict']['right_only'],1)
        self.assertEqual(tab['paired_uncertainty']['metrics']['strict']['percentile95_pp'],[25.,25.])

    def test_non_interchangeable_rewards(self):
        a,b = trial(0),trial(0,'true')
        b['receipt']['outcome']['strict'] = True
        cell = pair.match(request(0),a,b)
        self.assertTrue(cell['right']['strict'])
        self.assertFalse(cell['right']['witnessed'])
        self.assertFalse(cell['second_shared'])

    def test_stale_or_different(self):
        for key in ('first','second','end','physical','registration','goal'):
            with self.subTest(key=key):
                a,b = trial(0),trial(0)
                if key in ('first','second'):
                    b['receipt']['decisions'][int(key=='second')]['rgb'] = ['bad','view']
                elif key=='end':
                    b['receipt']['returns'][1]['end']['state'] = 'wrong'
                elif key=='physical':
                    b['physical'] = 'wrong'
                else:
                    b['registration']['goal' if key=='goal' else 'state'] = 'wrong'
                with self.assertRaises(ValueError):
                    pair.match(request(0),a,b)

    def test_refusal_is_not_wait(self):
        b = trial(0,route='INVALID')
        cell = pair.match(request(0),trial(0),b)
        self.assertEqual(cell['split'],'invalid')
        self.assertTrue(cell['second_shared'])
        self.assertFalse(cell['right']['second_ok'])
        b['receipt']['outcome'] = dict.fromkeys(pair.OUTCOMES,False)
        self.assertRaises(ValueError,pair.match,request(0),trial(0),b)

    def test_do_not_pool_incomplete_clusters(self):
        rows = fixture()
        for bad in ([],rows[1:],rows+rows[:1],[dict(rows[0],first='other')]+rows[1:]):
            self.assertRaises(ValueError,pair.summarize,bad)
        self.assertRaises(ValueError,pair.compare_verified,'selftest',[],[])

    def test_bootstrap_four_cells_stay_together(self):
        positive = [dict(left=dict.fromkeys(pair.METRICS,False),right=dict.fromkeys(pair.METRICS,True))]*4
        negative = [dict(left=r['right'],right=r['left']) for r in positive]
        out = pair.intervals([positive,negative])
        self.assertEqual(out['metrics']['retry'],dict(delta_pp=0.,percentile95_pp=[-100.,100.]))
        self.assertEqual(out['clusters'],2)


if __name__=='__main__':
    unittest.main()
