from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import audit303 as a
from vla_diag_rua_render_session import RenderSession
from vla_diag_rua_return_camera import Boundary,Commitment,SIZE


def stamp(tick,session='d'):
    return Boundary(session*64,'a'*64,tick,'b'*64,'c'*64,'supervisor','e'*64)


def expected(tick):
    pixels = tuple(bytes([k+tick//280])*SIZE for k in (10,20))
    return pixels,Commitment(stamp(tick),tuple(sha256(q).hexdigest() for q in pixels))


class Cost(unittest.TestCase):
    def setUp(self):
        self.active = self.n = 0
        self.pixels,self.proof = expected(280)

    @contextmanager
    def start(self):
        self.active += 1
        try:
            yield object()
        finally:
            self.active -= 1

    def draw(self,_):
        self.assertEqual(self.active,1)
        self.n += 1
        return self.pixels

    def session(self,k=3):
        return RenderSession('d'*64,self.start,self.draw,persistent=k>=2,share=bool(k%2))

    def test_lifetimes(self):
        for k in range(4):
            self.n = 0
            with self.session(k) as s:
                for tick in (280,560):
                    self.pixels,self.proof = expected(tick)
                    self.assertEqual(s.read(self.proof,lambda:stamp(tick)),self.pixels)
                    self.assertEqual(self.active,int(k>=2))
            self.assertEqual(self.active,0)
            self.assertEqual(self.n,[4,2,4,2][k])
            self.assertEqual(sum(r['created'] for r in s.calls),[4,2,1,1][k])
            self.assertEqual(sum(r['hit'] for r in s.calls),[0,2,0,2][k])
            with self.assertRaises(ValueError):
                s.read(self.proof,lambda:stamp(560))

    def test_fail_closed(self):
        with self.session() as s:
            with self.assertRaises(ValueError):
                s.read(self.proof,lambda:stamp(280,'f'))
            with self.assertRaises(ValueError):
                s.read(self.proof,lambda:stamp(280))
        self.assertEqual(self.n,0)

    def test_same_tick_twice(self):
        with self.session() as s:
            s.read(self.proof,lambda:stamp(280))
            with self.assertRaises(ValueError):
                s.read(self.proof,lambda:stamp(280))
        self.assertEqual(self.n,1)

    def test_mixed_pixels(self):
        with self.session() as s:
            self.pixels = self.pixels[:1]+expected(560)[0][1:]
            with self.assertRaises(ValueError):
                s.read(self.proof,lambda:stamp(280))
        self.assertEqual(self.active,0)

    def test_motion_during_hit(self):
        moves = iter([stamp(280)]*4+[stamp(560)])
        with self.session() as s:
            with self.assertRaises(ValueError):
                s.read(self.proof,lambda:next(moves))
        self.assertEqual(self.n,1)
        self.assertEqual(self.active,0)

    def test_pairing(self):
        visits = Counter((a,b) for seq in a_plan() for a,b in zip(seq,seq[1:]))
        self.assertEqual(len(visits),12)
        self.assertEqual(set(visits.values()),{4})
        self.assertEqual(a.pin(a.plan()),'a5395e7fa1bd1efbb5719e4880e987e4d563379143b2e1bd16906736e4229f91')

    def test_complete_recount(self):
        rows = a.public()
        data = []
        for i,seq in enumerate(a_plan()):
            group = []
            for mode in seq:
                calls = [dict(ns=100-mode,hit=bool(mode%2),produced=2-mode%2,tick=tick,
                              created=(int(tick==280) if mode>=2 else 2-mode%2)) for tick in (280,560)]
                group.append(dict(position=i,mode=mode,replay=rows[i]['replay'],close_ns=1,wall_ns=400,calls=calls))
            data.append(group)
        doc = a.report(data,rows)
        self.assertEqual(doc['paired']['per_read_to_both']['camera']['faster'],16)
        self.assertEqual(doc['paired']['per_read_to_both']['wall']['tied'],16)
        self.assertIsNone(doc['score'])
        data[0][0]['replay'] = data[1][0]['replay']
        with self.assertRaises(ValueError):
            a.report(data,rows)
        with self.assertRaises(ValueError):
            a.report(data[:-1],rows)


def a_plan():
    return a.plan()['orders']
