"""Schema controls only; in-memory fixtures are not live results."""
from copy import deepcopy
import unittest

import check188 as c
from check188 import live, p


def fixture(i):
    ref = p.native()[i//4][1]
    job = p.locked()[0][i]
    spec = live.blocks(job['path'],job['cut'])
    physical,clock = deepcopy(ref['physical']),deepcopy(ref['online']['clock'])
    clock['full']['complete_calls'] = len(spec)
    queries = [dict(frame=t,count=n,writer=w,packet='a'*64,output='b'*64,sent='b'*64) for t,n,w in spec]
    wire = dict(path=job['path'],cut=job['cut'],chunk=10,ticks=280,acknowledged=280,elapsed_ns=119_000_000_000,
                returned=len(live.grants(spec)),actionable=len(live.grants(spec)),commands=physical['commands_sha256'],
                until_cut='c'*64,queries=queries)
    return dict(ticket=p.ticket(i),wire=wire,physical=physical,exclusive_at_end=True,clock=clock,replay=ref['replay'],
                prefix=dict.fromkeys(('commands140','commands145','states140','states145'),'c'*64))


class Validate(unittest.TestCase):
    def test_within_path_and_cross_path(self):
        docs = [fixture(i) for i in range(4)]
        self.assertTrue(c.matched(0,docs))
        docs[3]['wire']['queries'][14]['packet'] = '1'*64
        report = c.pairs(0,docs)
        self.assertFalse(report['145']['packet'])
        self.assertFalse(report['SD']['first15_packets'])
        self.assertTrue(report['140']['packet'])
        self.assertTrue(report['DD']['native'])
        self.assertFalse(c.matched(0,docs))
        with self.assertRaises(ValueError):
            c.pairs(0,docs[:3])

    def test_incomplete_transport_and_physics(self):
        for change in (dict(acknowledged=279),dict(elapsed_ns=live.WALL_NS),dict(returned=0),dict(cut=140)):
            d = fixture(3)
            d['wire'].update(change)
            with self.assertRaises(ValueError):
                c.check(3,d)
        for edit in (dict(frame=146),dict(writer='skill'),dict(count=5),dict(sent='e'*64)):
            d = fixture(3)
            d['wire']['queries'][15].update(edit)
            with self.assertRaises(ValueError):
                c.check(3,d)
        d = fixture(1)
        d['physical']['end'] = '4'*64
        with self.assertRaises(ValueError):
            c.check(1,d)
        with self.assertRaises(ValueError):
            c.check(5,fixture(1))
