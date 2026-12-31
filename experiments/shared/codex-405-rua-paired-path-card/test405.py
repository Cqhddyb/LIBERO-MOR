"""Synthetic pairings derived from 403 validation only; never an extra empirical result."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_pair_paths as c
from vla_diag_pair_host import digest, motion, freeze

ARCHIVE = HERE.parents[2]/'artifacts/atlas-instruction-pairs-402.zip'
SRC = HERE.parent/'codex-403-atlas-paired-hybrid-host'


def examples(cat,phase):
    old = json.loads(gzip.decompress((SRC/(phase+'.json.gz')).read_bytes()))
    ids = [j['pair'] for j in old['ledger']['registration']['jobs'][::2]]
    sources = {s['id']:s for s in c.pairs.select(cat,ids)}
    group = []
    for key in c.ARMS:
        skill = digest('synthetic skill') if key=='hybrid' else None
        plan = freeze(cat,ids,digest('test '+key),skill,digest('synthetic only'),20)
        e = deepcopy(old)
        e['plan'] = digest(plan)
        e['ledger']['registration'] = plan['registration']
        for j,rec,t in zip(plan['registration']['jobs'],e['ledger']['records'],e['traces'],strict=True):
            rec['binding'] = j
            if key=='direct':
                t.update(grants=[])
                t['camera'].update(hits=0,requests=t['camera']['captures'])
                for b in t['blocks']:
                    rec['wait_ns'] -= b['skill_ns']
                    b.update(writer='direct',skill_ns=0)
            t['replayed'] = digest(motion(sources[j['pair']],rec,t))
        group.append([plan,digest(plan),e,digest(e)])
    return group


class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ARCHIVE.exists():
            raise unittest.SkipTest('build the 402 ZIP first')
        cls.cat = c.host.catalog(ARCHIVE)
        cls.groups = [examples(cls.cat,name) for name in ('pilot','others')]

    def compare(self,g):
        return c.compare(self.cat,g)

    def test_three_axes(self):
        card = self.compare(self.groups)
        self.assertEqual(card['inventory']['requests'],8)
        self.assertTrue(card['subset'] and not card['certified'])
        self.assertEqual(sum(g['matched'] for g in card['axes'].values()),8)
        self.assertEqual(sum(g['hybrid']['hits'] for g in card['axes'].values()),140)
        self.assertEqual(set(card['axes']),set(c.LABEL))
        self.assertEqual(c.outputs(card).keys(),{'report.html','requests.csv','card.json'})

    def test_clocks_and_evidence(self):
        for field in ('camera','replayed'):
            d,b = deepcopy(self.groups[0])
            b[2]['traces'][0][field] = {} if field=='camera' else digest('bad')
            b[3] = digest(b[2])
            with self.assertRaises((ValueError,KeyError)):
                self.compare([(d,b)])

    def test_unpaired_or_duplicate(self):
        a,b = self.groups
        for bad in ([],[a,a],[(a[0],b[1])],[(a[0],a[0])],[(a[1],a[0])]):
            with self.assertRaises(ValueError):
                self.compare(bad)
        d,b = deepcopy(a)
        b[0]['actor']['chunk'] = 10
        with self.assertRaises(ValueError):
            self.compare([(d,b)])
        d,b = deepcopy(a)
        d[2]['ledger']['records'].pop()
        d[3] = digest(d[2])
        with self.assertRaises(ValueError):
            self.compare([(d,b)])

    def test_differences(self):
        d,b = deepcopy(self.groups[0])
        x,y = (arm[2]['traces'][0] for arm in (d,b))
        u,v = (arm[2]['ledger']['records'][0]['signals'] for arm in (d,b))
        y['blocks'][1]['packet'] = digest('new')
        y['blocks'][0]['applied'] = digest('changed write')
        with self.assertRaises(ValueError):
            c.differences(x,y,u,v)
        y['commands'] = digest('new tape')
        v[12][0] += 1
        v[15][13] ^= 1
        result = c.differences(x,y,u,v)
        self.assertEqual([result[k] for k in ('first_action_block','first_input_block','first_contact_tick',
                                              'first_signal_tick','io_order')],[1,2,16,13,'action_first'])
        y['blocks'][0]['packet'] = digest('differs first')
        self.assertEqual(c.differences(x,y,u,v)['io_order'],'input_first')

    def test_equal_score_disagreement(self):
        d,b = deepcopy(self.groups[0])
        b[2]['traces'][0]['blocks'][1]['packet'] = digest('altered input')
        b[3] = digest(b[2])
        m = self.compare([(d,b)])['axes']['mover']
        self.assertEqual((m['unchanged_verdict_different_path'],m['matched']),(1,1))
        self.assertEqual([c.outcome(x) for x in ((0,0),(0,1),(1,0),(1,1))],['neither','gain','loss','kept'])

    def test_return_not_always_takeover(self):
        signals = [[0]*16 for _ in range(5)]
        signals[1][12] = 4
        trace = dict(blocks=[dict(at=i,writer=k) for i,k in enumerate(('skill','skill','direct','direct','skill'))],
                     grants=[dict(end=i,physical_can_act=i<5) for i in (1,2,5)])
        self.assertEqual(c.handbacks(trace,signals),dict(returns_touching=1,takeovers=1,takeovers_touching=1,
                                                         redelegations=1,exhausted=1))
        trace['blocks'].pop(2)
        with self.assertRaises(ValueError):
            c.handbacks(trace,signals)

    def test_output(self):
        card = self.compare(self.groups)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'card'
            c.emit(card,path,False)
            c.emit(card,path,True)
            with self.assertRaises(FileExistsError):
                c.emit(card,path,False)
            (path/'report.html').write_bytes(b'bad')
            with self.assertRaises(ValueError):
                c.emit(card,path,True)


if __name__=='__main__':
    ARCHIVE = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
