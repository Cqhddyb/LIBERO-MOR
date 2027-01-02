import copy
import json
from pathlib import Path
import hashlib
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan504 as plan
from plan504 import tool


def mock(order=('a', 'b')):
    ids = ['left', 'right', 'otherlayout']
    record = dict(left='a', right='a', otherlayout='b')
    raw, groups, gates = {}, {}, {}
    for k in order:
        gate = 'gate_'+k
        raw[gate] = b'control'
        gates[gate] = hashlib.sha256(raw[gate]).hexdigest()
        raw[k] = b''.join(json.dumps(dict(episode_id=i, handover_state_sha256=record[i]*64)).encode()+b'\n'
                          for i in reversed(ids) if not (i == 'right' and k == 'b'))
        groups[k] = [[k], plan.pin({k:hashlib.sha256(raw[k]).hexdigest()})]
    source = [list(order), ids, [0,0,1], ['111','101'], ['b'*64, 'a'*64, 'c'*64]]
    return raw, groups, gates, source


class Encoding(unittest.TestCase):
    def test_equivalent_programs(self):
        exports = {}
        exec(plan.portable(), exports)
        for fn in [exports['project'],plan.project.project]:
            self.assertEqual(fn(*mock()), [[0,0,0], [0,None,0], [1,0,1]])

    def test_before_parse(self):
        for name in ('gate_b', 'a'):
            raw, groups, gates, src = mock()
            raw[name] = b'not json'
            with self.assertRaisesRegex(ValueError, 'commitment'):
                plan.project.project(raw,groups,gates,src)
        for bad in (b'{"episode_id":"left","episode_id":"right"}\n', b'',
                    b'{"episode_id":"left","handover_state_sha256":null}\n'):
            raw, groups, gates, src = mock()
            raw['a'] = bad
            groups['a'][1] = plan.pin({'a':hashlib.sha256(bad).hexdigest()})
            with self.assertRaises(ValueError):
                plan.project.project(raw,groups,gates,src)

    def test_check(self):
        groups = [0,0,1]
        masks = [[True,True,True],[True,False,True]]
        original = [[0,1,0],[1,None,0]]
        tool.checked(groups, original, masks)
        for i,j,x in [(1,1,0),(0,2,False),(0,0,2),(0,1,None),(1,2,-1)]:
            bad = copy.deepcopy(original)
            bad[i][j] = x
            with self.assertRaises(ValueError):
                tool.checked(groups, bad, masks)

    def test_denominators(self):
        core,_,_,p = plan.inputs()
        starts = [['a'*64]*560, ['a'*64]*560, ['b'*64]*560]
        slot = next(i for i,e in enumerate(core) if e['probe']=='C2_rebind')
        starts[0][slot] = 'b'*64
        for i,e in enumerate(core):
            if e['probe']=='C2_rebind':
                starts[1][i] = None
        named = dict(zip('abc', tool.classes(p[2], starts)))
        masks = {k:[x is not None for x in v] for k,v in named.items()}
        d = tool.study(core,named,masks)
        self.assertEqual(d['pairs'][0]['overall'], dict(shared=480,equal=480,status='match'))
        self.assertEqual(d['pairs'][0]['by_probe']['C2_rebind']['status'], 'unavailable')
        self.assertEqual(d['all']['overall']['equal'], 0)
        self.assertEqual(len(d['within']['a']['conflicting_positions']), 1)
        self.assertEqual(d['within']['b']['conflicting_positions'], [])

    def test_complete(self):
        _,_,_,p = plan.inputs()
        rows = [[0 if bit=='1' else None for bit in mask] for mask in p[3]]+[[0]*560]
        self.assertEqual(len(plan.validate(p, rows)),11)
        rows[-1].pop()
        with self.assertRaises(ValueError):
            plan.validate(p, rows)
