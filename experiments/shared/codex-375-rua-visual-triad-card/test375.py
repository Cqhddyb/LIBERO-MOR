"""Entirely synthetic validation. No model, simulator, real frames or task execution."""
import copy
import csv
import io
from itertools import product
from pathlib import Path
import struct
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_triad_card as app
import vla_diag_rua_triad_report as metrics
from vla_diag_rua_triad_card import pin, sha, encode


def clock():
    return dict(zip(app.CLOCK, [1200,200,300,400,300,275,350,800], strict=True))


def demo():
    """All eight D/S/H outcomes four times each. Every receipt and time is fictional."""
    plan = app.manifest(pin('invented host'))
    trials = []
    for k, item in enumerate(plan['roster']):
        i, j = item['index'], item['role']
        gap = app.references()[i]['screens'][j]['start']['gap_um'] * (-1 if j else 1)
        requested = k % 16 != 2
        for key, mode in zip(item['keys'], item['order'], strict=True):
            bit = app.MODES.index(mode)
            ok = bool(k & (4 >> bit))
            z = [10000]*280
            cut, _ = app.authority(mode, requested, z)
            offers = [pin([k,'b']), pin([k,'s'])]
            command = offers[0] if not cut else offers[1] if cut == 280 else pin([k,'mix'])
            signals = [[0]*14+[7,0] for _ in range(280)]
            if ok:
                signals[255][12] = 1 << j
                for t in range(255,280):
                    signals[t][4*j] = gap
            chain = [pin(0)]*2+[pin(bool(cut))]*253+[pin(command)]*25
            m = dict(key=key, start=item['start'], raw=pin(command), states=pin(chain), signals=signals,
                     commands=command, sim_us=14000000)
            trials.append(dict(mode=mode, request=item['request'], policy=plan['policy'], front=item['front'],
                               reads=1, x=3, packets=[pin([k])]*2, offers=offers, slots=[None,1], delta=[2,255],
                               requested=requested, owners='S'*cut+'B'*(280-cut), clock=clock(), z=z,
                               chain=chain, motion=m, replay=pin([3,z,m])))
    return dict(plan=plan, trials=trials)


def check(doc):
    return app.recount(doc,pin(doc['plan']),pin(doc))


def refresh(r):
    r['replay'] = pin([r['x'], r['z'], r['motion']])


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = demo()
        cls.rows = check(cls.doc)
        cls.card = metrics.report(cls.rows,pin(cls.doc['plan']),pin(cls.doc),cls.doc['plan']['policy'],None)

    def test_exact_bootstrap(self):
        for changes in [[0],[-2,2],[0,2,-1],[2,2,-2,1,1]]:
            vals = sorted(sum(d) for d in product(changes,repeat=len(changes)))
            self.assertEqual(metrics.reset_interval(changes), [vals[(len(vals)*n-1)//40] for n in (1,39)])

    def test_all_transitions(self):
        c = self.card
        self.assertEqual(c['episodes'],96)
        self.assertEqual(c['two_role_denominator'],16)
        self.assertEqual(c['by_target']['butter']['two_role_denominator'],0)
        self.assertIsNone(c['by_target']['butter']['modes']['skill']['two_roles'])
        self.assertEqual(c['modes']['direct']['known'],0)
        self.assertEqual(c['modes']['skill']['known'],32)
        self.assertEqual(c['modes']['hybrid']['cost']['wait_ns'],32*700)
        self.assertEqual(c['modes']['direct']['cost']['wait_p95_ns'],700)
        for comp in c['pairs'].values():
            self.assertEqual([comp[k] for k in ('kept','lost','gained','neither','net')], [8,8,8,8,0])
        v = c['portfolio']
        self.assertEqual(v['hybrid_only'],4)
        self.assertEqual(v['missed_either'],12)
        self.assertEqual(v['skill_opportunities'],8)
        self.assertEqual(v['skill_not_requested'],2)
        self.assertEqual(v['skill_requested_but_failed'],2)
        self.assertEqual(v['skill_converted'],4)
        self.assertEqual(c['returns']['cap'],30)

    def test_order_and_seals(self):
        doc = self.doc
        self.assertRaises(ValueError,app.recount,doc,pin(doc),pin(doc))
        self.assertRaises(ValueError,app.recount,doc,pin(doc['plan']),pin(None))
        self.assertRaises(ValueError,app.manifest,'invalid')
        t = doc['trials']
        for bad in [t[:-1], t[::-1], [t[1],t[0],*t[2:]], [*t[:2],t[1],*t[3:]]]:
            self.assertRaises(ValueError,check,dict(doc,trials=bad))
        self.assertRaises(ValueError,check,dict(doc,plan=dict(doc['plan'],wall_ns=1)))

    def test_wrong_costs(self):
        for k in app.CLOCK:
            self.assertRaises(ValueError,app.check_clock,dict(clock(),**{k:False}))
        for k in app.CLOCK[:-1]:
            self.assertRaises(ValueError,app.check_clock,dict(clock(),**{k:3000}))
        self.assertRaises(ValueError,app.check_clock,dict(clock(),replay=app.task.WALL_NS))

    def test_reject_even_if_resealed(self):
        doc = self.doc
        t = doc['trials']
        for name,bad in [('x',4),('owners','S'*280),('requested',False),('front',pin(3)),('reads',2),
                         ('slots',[True,1]),('packets',[pin(1),pin(2)]),('packets',[pin(2)]*2),
                         ('delta',[1,255]),('delta',[2,2,255]),('slots',[1,2]),('policy',pin(4))]:
            r = dict(t[2],**{name:bad})
            refresh(r)
            self.assertRaises(ValueError,check,dict(doc,trials=[t[0],t[1],r,*t[3:]]))
        for name,bad in [('key',t[0]['motion']['key']),('sim_us',14_000_001),('states',pin(3)),
                         ('commands',t[0]['motion']['commands'])]:
            r = dict(t[2],motion=dict(t[2]['motion'],**{name:bad}))
            refresh(r)
            self.assertRaises(ValueError,check,dict(doc,trials=[t[0],t[1],r,*t[3:]]))
        self.assertRaises(ValueError,check,dict(doc,trials=[dict(t[0],replay=pin(1)),*t[1:]]))

    def test_physics_before_first_change(self):
        doc = self.doc
        t = doc['trials']
        for what in ('z','signal','chain'):
            r = copy.deepcopy(t[2])
            if what == 'signal':
                r['motion']['signals'][254][1] += 1
            if what == 'z':
                r['z'][255] += 1
            if what == 'chain':
                r['chain'][254] = pin('drift')
                r['motion']['states'] = pin(r['chain'])
            refresh(r)
            self.assertRaises(ValueError,check,dict(doc,trials=[t[0],t[1],r,*t[3:]]))

    def test_authority_and_zero_change(self):
        z = [0]*280
        z[222] = z[223] = 100000
        self.assertEqual(app.authority('hybrid',True,z),(223,'rise'))
        self.assertEqual(app.authority('hybrid',False,z),(0,None))
        self.assertEqual(app.authority('skill',True,z),(280,None))
        z[222] = z[223] = 0
        z[255] = 100000
        self.assertEqual(app.authority('hybrid',True,z),(255,'cap'))
        left = self.doc['trials'][0]
        right = dict(left,owners='S'*255+'B'*25,delta=[256])
        score = dict(strict=False,matched=None)
        pair = app.contrast(right,left,score,score)
        self.assertEqual((pair['writer_ticks'],pair['changed_ticks'],pair['first_change']),(255,0,None))
        right['motion'] = dict(right['motion'],raw=pin('mismatch'))
        self.assertRaises(ValueError,app.contrast,right,left,score,score)

    def test_native_projection(self):
        raw = bytes(256*256*3)
        plan = copy.deepcopy(self.doc['plan'])
        # Mock only this unit's camera. End-to-end recount rejects the altered roster.
        item = plan['roster'][0]
        item['front'] = sha(raw)
        packet = struct.pack('<i',3)+app.task.generate(0,0)[0]['instruction'].encode()+b'\n'+raw
        a = bytes(280*28)
        b = struct.pack('<f',-0.)+a[4:]
        h = copy.deepcopy(self.doc['trials'][2])
        h['motion']['commands'] = sha(b)
        args = dict(front=raw,reads=1,x=3,received=(packet,packet),proposals=(a,b),slots=(None,None),
                    requested=True,owners=h['owners'],clock=h['clock'],applied=b,z=h['z'],chain=h['chain'],
                    motion=h['motion'],replayed=copy.deepcopy([3,h['z'],h['motion']]))
        def export(**overrides):
            return app.project_trial(plan,0,0,'hybrid',**dict(args,**overrides))
        self.assertEqual(export()['delta'],[0])
        for bad in [dict(front=b''),dict(received=(packet,b'')),dict(applied=a),dict(reads=2),
                    dict(replayed=[3,h['z'],h['motion']]),dict(requested=False),dict(applied=a[:-1])]:
            self.assertRaises(ValueError,export,**bad)
        for val in (float('nan'),float('inf'),1.001):
            invalid = struct.pack('<f',val)+a[4:]
            self.assertRaises(ValueError,app.inspect_actions,'S'*280,[a,invalid],invalid)

    def test_outputs_and_duplicates(self):
        files = metrics.products(self.rows,self.card)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(files['requests.csv'].decode())))),32)
        self.assertIn(b'NC',files['requests.csv'])
        self.assertNotIn(b'<script',files['report.html'])
        self.assertNotIn(b'http:',files['report.html'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'receipt.json'
            path.write_bytes(b'{"x":1,"x":2}')
            self.assertRaises(ValueError,app.load_projection,path)


if __name__ == '__main__':
    unittest.main()
