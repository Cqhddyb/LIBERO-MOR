"""Synthetic time series and receipts only. No rendering, participant or physics dispatch."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handback439 as study
from handback439 import host, runtime, sha, digest, task
from test438 import lift, quiet


class Image:
    shape, dtype = (256, 256, 3), 'uint8'

    def __init__(self, name):
        self.data = name.encode('ascii')

    def tobytes(self):
        return self.data


class Camera:
    def __init__(self):
        self.screen = dict(start=dict(end='d'*64), rgb={}, mask='c'*64, pixels=[72, 34, 786])
        self.calls = []

    def capture(self, name):
        self.calls.append(name)
        self.screen['rgb'][name] = sha(name.encode('ascii'))
        return Image(name)


def screen():
    c = Camera()
    for v in host.view.CAMERAS:
        c.capture(v)
    return c.screen


def fixture():
    s = screen()
    start = dict(id='fixture', seed=1, screen=s, ticks=280, wall_limit_ns=120000000000,
                 requests=[digest(['test', i]) for i in range(4)], bddl=[digest(i) for i in range(4)],
                 meanings=[task.generate(0, i)[0]['semantic'] for i in range(4)])
    cat = dict(starts=[start])
    plan = host.freeze(cat, None, digest(1), digest(2), digest(3), 10)
    ev = dict(plan=digest(plan), units=[])
    for j, job in enumerate(plan['jobs']):
        signals = lift(j)
        blocks, aux, grants = [], [], []
        for k in range(28):
            a = digest([j, k])
            skill = k < 5
            blocks.append(dict(at=k*10, packet=a, writer='skill' if skill else 'direct', upper_ns=5,
                               skill_ns=2 if skill else 0, selected=a, applied=a))
            aux.append(dict(applied=a, axes=a, grip=a, contacts=a, state=a))
            if skill:
                end = k*10+10
                grants.append(dict(start=k*10, end=end, limit=end, reason='completed', returned=True,
                                   remaining=280-end, physical_can_act=True))
        row = dict(binding=job, signals=signals, sim_us=14000000, wall_ns=300, wait_ns=150)
        t = dict(screen=digest(s), blocks=blocks, grants=grants, camera=dict(requests=66, captures=56, hits=10, ns=10),
                 commands=a, states=a, raw=a, replay_ns=300)
        t['replayed'] = digest(host.contact.host.motion(start, row, t))
        proj = host.view.project(s)
        first = host.view.explain(job['key'], proj, proj, 'returned',
                                  {k:proj['fields'][k] for k in ('front', 'wrist')})
        ev['units'].append(dict(record=row, trace=t, first=first, blocks=aux, attested=digest([t['replayed'], aux])))
    return cat, plan, ev


class TestLiftHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat, cls.plan, cls.ev = fixture()

    def verify(self, ev):
        return host.verify(self.cat, self.plan, digest(self.plan), ev, digest(ev))

    def test_card(self):
        r = self.verify(self.ev)
        self.assertEqual(r['card']['episodes']['strict'], 4)
        self.assertEqual((r['card']['all_four'], r['card']['returned'], r['card']['next_direct']), (1, 20, 4))
        self.assertEqual(r['card']['loaded_takeovers'], 4)
        self.assertEqual(r['transport']['hits'], 40)
        self.assertFalse(r['certified'])

    def test_key(self):
        actor = self.plan['actor']
        again = host.freeze(self.cat, ['fixture'], **actor)
        self.assertEqual(self.plan, again)
        with self.assertRaises(ValueError):
            host.freeze(self.cat, ['fixture','fixture'], **actor)
        for h in (0, 3, 40, True):
            with self.assertRaises(ValueError):
                host.freeze(self.cat, None, **dict(actor, chunk=h))

    def test_reject_tampering(self):
        for field in ('camera','writer','selected','role','replay','grip','first','packet','control','attested','signal'):
            ev = deepcopy(self.ev)
            u = ev['units'][0]
            tr = u['trace']
            if field == 'camera':
                tr['camera']['hits'] -= 1
            elif field == 'writer':
                tr['blocks'][0]['writer'] = 'direct'
            elif field == 'selected':
                tr['blocks'][0]['selected'] = '0'*64
            elif field == 'role':
                u['record']['binding']['role'] = 1
            elif field == 'replay':
                tr['replayed'] = '0'*64
            elif field == 'grip':
                u['blocks'][7]['grip'] = '1'*64
            elif field == 'first':
                u['first']['trial'] = '1'*64
            elif field == 'packet':
                tr['blocks'][0]['packet'] = None
            elif field == 'control':
                tr['grants'][4]['returned'] = False
            elif field == 'attested':
                u['attested'] = '4'*64
            else:
                u['record']['signals'][140][1] += 1
            with self.assertRaises(ValueError, msg=field):
                self.verify(ev)

    def test_partial(self):
        ev = deepcopy(self.ev)
        ev['units'].pop()
        with self.assertRaises(ValueError):
            self.verify(ev)

    def test_unknown_not_wrong(self):
        grades = [host.judge(lift(i), 0) for i in range(4)]
        self.assertEqual([g['completed'] for g in grades], list(range(4)))
        self.assertIsNone(host.judge([quiet() for _ in range(280)], 0)['completed'])

    def test_end_not_a_takeover(self):
        rows = lift()
        rows[50] = quiet()
        blocks = [{'writer':'skill' if k in (4, 27) else 'direct'} for k in range(28)]
        events = host.transitions(rows, 0, blocks, 10)
        self.assertTrue(events[0]['loaded'] and events[0]['no_longer_loaded_next'])
        self.assertEqual(events[1]['next'], 'budget_end')
        self.assertIsNone(events[1]['no_longer_loaded_next'])

    def test_independent_channels(self):
        d = self.ev['units'][0]
        f = deepcopy(d)
        f['blocks'][15]['grip'] = 'f'*64
        z = study.contrast(d, deepcopy(d), f)
        self.assertTrue(z['direct_hybrid_identical'] and z['fault_prefix'])
        f['trace']['blocks'][15]['packet'] = '0'*64
        self.assertFalse(study.contrast(d, d, f)['fault_prefix'])
        f['blocks'][15]['axes'] = 'f'*64
        with self.assertRaises(ValueError):
            study.contrast(d, d, f)

    def test_prevent_recapture(self):
        a, b = host.view.CAMERAS
        for fault in (False, True):
            c = Camera()
            s = screen()
            if fault:
                s['pixels'][0] += 1
            w = runtime.Witness(c, dict(key=digest(123), screen=digest(s)), s)
            w.capture(a)
            if fault:
                with self.assertRaises(ValueError):
                    w.capture(b)
                self.assertEqual(w.receipt['different'], ['visibility'])
                with self.assertRaises(ValueError):
                    w.capture(a)
            else:
                w.capture(b)
                self.assertTrue(w.receipt['admitted'])
            self.assertEqual(c.calls, [a,b])


if __name__ == '__main__':
    unittest.main()
