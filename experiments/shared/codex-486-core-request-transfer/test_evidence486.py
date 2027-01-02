from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence486 as p


class Projection(unittest.TestCase):
    def test_bytes(self):
        raw = {'gate':b'123','one':b'a\r\n','two':b'b\n'}
        files = {'policy':['gate','one','two']}
        headers = {'policy':dict(gate_sha256=p.sha256(b'123').hexdigest())}
        binding = {'policy':dict(shards_sha256=p.pin({k:p.sha256(raw[k].replace(b'\r\n',b'\n')).hexdigest()
                                                      for k in ('one','two')}))}
        def check(x):
            p.verify_bytes(x,files,headers,binding)
        check(raw)
        for changed in [dict(raw,gate=b'12'),dict(raw,one=b'a'),dict(raw,foo=b'x'),dict(raw,one=raw['two']),{}]:
            with self.assertRaises(ValueError):
                check(changed)
        with self.assertRaises(ValueError):
            p.decode(b'{"item":1,"item":2}')

    def test_mixed_shards(self):
        expected = {k:dict(shards=8 if k=='univla' else p.a.read(p.ORIGINAL/'core_firsts.json')['models'][k]['shards'])
                    for k in p.history.MODELS}
        names = p.filenames(expected)['univla'][1:]
        self.assertEqual(len(set(names)),8)
        ids = [tuple(map(int,f.split('shard')[1].split('.')[0].split('of'))) for f in names]
        self.assertTrue(all(sum(j%n==i for i,n in ids)==1 for j in range(560)))

    def test_time(self):
        self.assertEqual(p.timing({}),[None,None])
        self.assertEqual(p.timing(dict(replan_latencies_ms=[0.001,0.008,1.34])),[3,1349])
        for values in ([],[True],[0.0001],[float('inf')],[-1]):
            with self.assertRaises(ValueError):
                p.timing(dict(replan_latencies_ms=values))

    def test_same_action_consistency(self):
        score = dict(terminal_contact_steps={},goal_maintained=True,shortcut_goal_maintained=True,
                     strict=True,shortcut_strict=True,relaxed=True,other_run3=False)
        row = dict(score=score,handover_state_sha256='0'*64,executed_actions_sha256='1'*64,
                   terminal_state_sha256='2'*64,allowed_receivers=[])
        pair = p.project_pair(row,row)
        self.assertEqual(pair[:4],[True]*4)
        for k in ('terminal_state_sha256','handover_state_sha256'):
            with self.assertRaises(ValueError):
                p.project_pair(row,dict(row,**{k:'3'*64}))
        y = deepcopy(row)
        y['score'].update(shortcut_goal_maintained=False,shortcut_strict=False)
        with self.assertRaises(ValueError):
            p.project_pair(row,y)
        y['executed_actions_sha256'] = '4'*64
        self.assertEqual(p.project_pair(row,y)[:4],[True,False,True,False])
        y['score']['shortcut_strict'] = 0
        with self.assertRaises(ValueError):
            p.project_pair(row,y)
