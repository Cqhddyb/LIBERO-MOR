"""Adversarial checks on artificial inputs only."""
from itertools import product
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import crossed334 as c


def fixture(track='native',surfaces=2):
    words = [c.pin('a'),c.pin('b' if track=='native' else 'a')]
    rows = [dict(objects=['box','cup'],task='x',surface=str(i),reset=c.pin(i),text=list(words),
                 ids=[str(2*i),str(2*i+1)]) for i in range(surfaces)]
    p = dict(schema=c.VERSION,track=track,peers=['x','y'],parent=c.pin('source'),rows=rows)
    flags = dict(strict=True,low_impact=True)
    if track=='native':
        flags.update(ever=True,first_pass=True,low_regrasp=False)
        ref = None
    else:
        flags.update(valid=True,retry=False,route_ok=True,witnessed=True)
        ref = [dict.fromkeys(c.FIELDS[track],0) for _ in rows]
    peers = {k:{x:dict(flags) for r in rows for x in r['ids']} for k in p['peers']}
    if ref:
        for log in peers.values():
            for i in range(1,2*surfaces,2):
                log[str(i)]['retry'] = True
    return p,dict(plan=c.pin(p),sources={k:c.pin(k) for k in peers},peers=peers,required=ref)


def calc(p,e):
    return c.score(p,e,c.pin(p),c.pin(e))


class TestCrossed(unittest.TestCase):
    def test_all_patterns(self):
        m = list(product([False,True],repeat=4))
        out = c.shapes(m)
        self.assertEqual(list(out['shapes'].values()),[1,4,2,2,2,4,1])
        self.assertEqual(set(out['patterns'].values()),{1})
        self.assertEqual(out['same_direction_across_surfaces'],c.fraction(8,32))
        self.assertEqual(out['both_directions'],c.fraction(8,32))
        self.assertEqual(out['any'],c.fraction(15,16))

    def test_half_is_not_a_signature(self):
        for bits,key in [('0011','one_surface'),('1010','one_direction'),('0110','diagonal')]:
            p,e = fixture()
            for j,t in enumerate(bits):
                e['peers']['x'][str(j)].update(strict=t=='1',first_pass=False)
            r = calc(p,e)['metrics']['strict']
            self.assertEqual(r['by_peer']['x']['original']['rate'],.5)
            self.assertEqual(r['by_peer']['x']['shapes'][key],1)
            self.assertEqual(r['matched']['right_only'],1)
            self.assertIsNone(r['equal_object_pair']['percentile95'])

    def test_reuse(self):
        r = calc(*fixture(surfaces=4))
        self.assertEqual(r['design']['positions_by_reuse'],{'3':8})
        self.assertEqual(r['metrics']['strict']['matched']['both'],6)
        self.assertEqual(r['metrics']['strict']['by_peer']['x']['original']['n'],8)

    def test_single_surface(self):
        r = calc(*fixture(surfaces=1))
        self.assertEqual(r['design']['paired_positions'],0)
        self.assertEqual(r['design']['positions_by_reuse'],{'0':2})
        r = r['metrics']['strict']
        self.assertIsNone(r['by_peer']['x']['all_four']['rate'])
        self.assertIsNone(r['equal_object_pair']['mean'])

    def test_matched_clusters_not_rectangles(self):
        out = c.interval({i:[(False,True)]*6 if i==0 else [(True,True)] for i in range(5)})
        self.assertEqual(out['mean']['right_minus_left'],.2)
        self.assertEqual(out['percentile95']['right'],[1,1])
        self.assertEqual(out['draws'],10000)

    def test_no_opportunity(self):
        p,e = fixture('rua')
        e['required'][1]['strict'] = None
        r = calc(p,e)['metrics']
        self.assertEqual(r['strict']['switch']['required_on_one'],1)
        self.assertIsNone(r['strict']['switch']['peers']['x']['all']['rate'])
        self.assertEqual(r['witnessed']['switch']['peers']['x']['all']['rate'],1)

    def test_invalid_reply_stays(self):
        p,e = fixture('rua')
        e['peers']['y']['3'].update(strict=False,low_impact=False,witnessed=False,valid=False,route_ok=False)
        r = calc(p,e)['metrics']['strict']
        self.assertEqual(r['by_peer']['y']['original'],c.fraction(3,4))
        self.assertEqual(r['switch']['peers']['y']['all'],c.fraction(0,1))
        self.assertEqual(r['switch']['peers']['y']['choices'],c.fraction(1,1))

    def test_no_false_recovery(self):
        p,e = fixture('rua')
        e['peers']['y']['3']['retry'] = False
        with self.assertRaises(ValueError):
            calc(p,e)

    def test_reject_direction_drift(self):
        for key,value in [('reset',c.pin(0)),('ids',['0','3']),('surface','0'),('text',[c.pin('x'),c.pin('y')])]:
            p,e = fixture()
            p['rows'][1][key] = value
            with self.subTest(key=key),self.assertRaises(ValueError):
                c.design(p,c.pin(p))

    def test_reject_partial_and_incompatible(self):
        for changes in ({'ever':False},{'strict':1},{'low_regrasp':True},{'first_pass':None}):
            p,e = fixture()
            e['peers']['x']['0'].update(changes)
            with self.assertRaises(ValueError):
                calc(p,e)
        p,e = fixture()
        e['peers']['y'].pop('2')
        with self.assertRaises(ValueError):
            calc(p,e)

    def test_external_locks(self):
        p,e = fixture()
        for i,j in [(c.pin(e),c.pin(e)),(c.pin(p),c.pin(p))]:
            with self.assertRaises(ValueError):
                c.score(p,e,i,j)

    def test_io(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            path = here/'doc.json.gz'
            p,_ = fixture()
            c.save(path,p)
            self.assertEqual(c.load(path),p)
            with self.assertRaises(FileExistsError):
                c.save(path,p)
            path = here/'bad.json'
            path.write_bytes(b'{"a":1,"a":true}')
            with self.assertRaises(ValueError):
                c.load(path)


if __name__=='__main__':
    unittest.main()
