"""The v1 compact hash cannot substitute for original replay evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence446 as e
from evidence446 import digest


def fixture():
    table = [{k:digest([i,k]) for k in ('axes','grip','state','contacts','applied')} for i in range(28)]
    m = dict(delivered=[u['applied'] for u in table])
    v = dict(attested=digest([digest(m),table]),replayed=digest(m),replay_ns=1)
    return dict(motion=m,commitments=table,first={},replay=v,blocks=digest(table),stats={})


class Test(unittest.TestCase):
    def test_original_is_retained(self):
        u = fixture()
        v = e.compact(u)
        self.assertEqual(u,fixture())
        self.assertNotEqual(v['replay']['attested'],u['replay']['attested'])
        self.assertEqual(v['replay']['attested'],digest([digest(u['motion']),u['blocks']]))
        with self.assertRaises(ValueError): e.compact(v)
        with self.assertRaises(ValueError): e.compact(dict(u,replay=v['replay']))

    def test_tamper(self):
        for k in ('axes','grip','state','contacts','applied'):
            u = fixture()
            u['commitments'][0][k] = '0'*64
            u['blocks'] = digest(u['commitments'])
            with self.assertRaises(ValueError): e.compact(u)
        for mutated in (fixture()['commitments'][::-1],fixture()['commitments'][:-1]):
            u = fixture()
            u['commitments'] = mutated
            u['blocks'] = digest(mutated)
            u['replay']['attested'] = digest([digest(u['motion']),mutated])
            with self.assertRaises(ValueError): e.compact(u)

    def test_frontier(self):
        data = e.a.design()
        for model,roles in [('molmo',[2,3]),('tbd',[0,1,2,3])]:
            self.assertEqual([j['role'] for j in e.remaining(data[1],model)],roles)

if __name__ == '__main__': unittest.main()
