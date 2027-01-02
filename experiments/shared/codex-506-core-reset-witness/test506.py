import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import anchors506 as a
from project506 import compare

X,Y,Z = [c*64 for c in 'abc']


def pack(x):
    return json.dumps(x,sort_keys=True,separators=(',',':')).encode()


def case(starts=(('a',X),('b',Y)), gate=Y):
    g = dict(model_id='m',gate_passed=True,handover_state_sha256=gate)
    d = {'gate03_m.json':pack(g), 'seg':b''.join(pack(dict(episode_id=k,handover_state_sha256=h))+b'\n'
                                               for k,h in starts)}
    files = {'m':[['seg'],a.pin({'seg':a.worker.hashlib.sha256(d['seg']).hexdigest()})]}
    return d,files,{'gate03_m.json':a.pin(g)},[['m'],'a',[['ref',[['a',X],['b',X]]]]]


class Tests(unittest.TestCase):
    def test_public(self):
        _,_,plan,_,pairs,layout,cl = a.inputs()
        self.assertEqual(a.pin(plan),'c3325af11fc7ffed69cad2207f57ae0c5354fe7d7dffa7b567093430d9e48b43')
        self.assertEqual((len(cl),len({layout[k] for k in cl})),(66,51))
        self.assertEqual(pairs['tool/external_03']['starts'],dict(n=24,exact=0))
        self.assertEqual(pairs['feasible_c1/external_03']['starts'],dict(n=11,exact=11))
        self.assertEqual(a.support({},{}),dict(n=0,exact=None))

    def test_portable(self):
        env = {}
        exec(a.portable(),env)
        for f in (compare,env['compare']):
            self.assertEqual(f(*case()),[[False,True,False]])
            self.assertEqual(f(*case((('b',Y),('a',X)),X)),[[True,True,False]])

    def test_integrity_before_decoding(self):
        for name, reason in [('seg','shard commitment'),('gate03_m.json','gate hash')]:
            args = case()
            args[0][name] = b'not json'
            with self.assertRaisesRegex(ValueError,reason):
                compare(*args)

    def test_inventory(self):
        for starts in ((('a',X),), (('a',X),('a',Z),('b',Y)), (('a',X),('b',None))):
            with self.assertRaises(ValueError):
                compare(*case(starts))
        with self.assertRaises(ValueError):
            compare(*case(gate='unbound'))
        with self.assertRaises(ValueError):
            a.worker.unique([('a',X),('a',Y)])

    def test_tool_tracks(self):
        rows = [dict(track=t,episode_id='s',handover=X,cpu={k:True for k in
                ('passed','terminal_state_exact','handover_match','score_match')}) for t in a.TRACKS]
        self.assertEqual(a.tool_pairs(rows,{'s'}),{'s':X})
        for bad in (rows[:1], rows+rows, [rows[0],dict(rows[1],handover=Y)]):
            with self.assertRaises(ValueError):
                a.tool_pairs(bad,{'s'})
        with self.assertRaises(ValueError):
            a.collapse({'s':X,'t':Y},{'s':0,'t':0})

    def test_contradiction(self):
        d = dict(tool={'a':X,'b':X},external_03={'a':Y,'b':Y},m={'a':X})
        params = ([['m'],'a',[['tool',list(d['tool'].items())]]],d,{'a':0,'b':0},{'a':[0,1],'b':[0,1]})
        a.verify([[True,True,True]],*params)
        for bits in ([False,True,True],[True,True,False],[1,True,True],[True,True]):
            with self.assertRaises(ValueError):
                a.verify([bits],*params)
        with self.assertRaises(ValueError):
            a.verify([[True,True,True]],*params[:-1],{'a':[0,0],'b':[0,0]})


if __name__ == '__main__':
    unittest.main()
