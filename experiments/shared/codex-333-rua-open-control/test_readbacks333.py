"""Offline tests of the separate readback exercise, never physical acquisition."""
from copy import deepcopy
import gzip
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import collect_readbacks333 as acquire
import readbacks333 as rb
from readbacks333 import pin


def picture(job):
    channels = dict(instruction=job['instruction'],front=pin(1),wrist=pin(2),state=pin(3))
    return dict(channels=channels,packet=pin(list(channels.values())),camera_ns=3)


def modify(shot,channel):
    shot['channels'][channel] = pin('changed')
    shot['packet'] = pin([shot['channels'][k] for k in rb.pc.FIELDS])


def fixture(job):
    ref = rb.anchors()[job['label']][1]['reset']
    states = [pin([job['label'],i]) for i in range(280)]

    def group(i,n):
        delta = {k:dict(changed=0,max_abs=0,sum_abs=0) for k in ('front','wrist')} if n==2 else None
        return dict(samples=[picture(job) for _ in range(n)],tick=i,delta=delta,
                    state=states[i-1] if i else ref['end'])
    return dict(key=job['key'],reset=pin(ref),command=rb.plan()['command'],states=states,
                warm=group(None,2),calls=[group(i,job['reads']) for i in range(0,280,10)],
                wall_ns=200,sim_ns=14_000_000_000)


class HostTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = rb.plan()
        cls.doc = dict(plan=pin(cls.spec),trials=[fixture(j) for j in cls.spec['jobs']])

    def test_exercise(self):
        expected = b''.join(struct.pack('<7f',x,y,0,0,0,0,-1)
                            for _ in range(7) for x,y in [(1/32,0),(-1/32,0),(0,1/32),(0,-1/32)] for _ in range(10))
        self.assertEqual(rb.exercise().tobytes(),expected)
        self.assertEqual([j['id'] for j in self.spec['jobs']],
                         [k+p for k in ('130p','132p','230p','232p') for p in
                          (('S1','D1','D2','S2') if k.endswith('0p') else ('D1','S1','S2','D2'))])
        self.assertEqual(len({j['key'] for j in self.spec['jobs']}),16)
        self.assertEqual(len({j['seed'] for j in self.spec['jobs']}),4)

    def test_all_contrasts_and_timing(self):
        card = rb.verify(self.doc,pin(self.doc))
        self.assertEqual((card['starts'],card['processes'],card['ticks'],card['actor_calls'],card['score']),
                         (4,16,4480,0,None))
        self.assertEqual({k:(v['compared'],v['different']) for k,v in card['contrasts'].items()},
                         dict(S1_S2=(112,0),D1_D2=(112,0),S1_D1=(112,0),S2_D2=(112,0),
                              warmup=(16,0),warm_to_tick0=(16,0),same_tick=(224,0)))
        for mode,n in [('S',224),('D',448)]:
            self.assertEqual(card['clocks'][mode],dict(runs=8,camera_pairs=n,wall_ns=1600,
                             camera_ns=n*3,actor_wait_ns=0,sim_ns=112_000_000_000))

    def test_measure_not_select(self):
        doc = deepcopy(self.doc)
        modify(doc['trials'][0]['calls'][12]['samples'][0],'state')
        group = doc['trials'][1]['calls'][2]
        modify(group['samples'][0],'wrist')
        group['delta']['wrist'] = dict(changed=1,max_abs=7,sum_abs=8)
        diffs = rb.verify(doc,pin(doc))['contrasts']
        self.assertEqual(diffs['S1_S2']['issues'],[dict(context='130p:120',channels=['state'])])
        self.assertEqual(diffs['same_tick']['issues'],[dict(context='130pD1:20',channels=['wrist'])])
        self.assertEqual(diffs['same_tick']['pixels']['wrist'],group['delta']['wrist'])
        self.assertEqual(diffs['S1_D1']['different'],2)
        self.assertEqual(diffs['D1_D2']['different'],1)
        self.assertEqual(diffs['S2_D2']['different'],0)

    def test_resealed_failures(self):
        for fault in ('clock','wall','state','command','packet','image','delta','read','text',
                      'more','order','missing','tick','score','reset','state_link','bool'):
            doc = deepcopy(self.doc)
            rows = doc['trials']
            row = rows[1]
            call = row['calls'][0]
            primary = call['samples'][0]
            if fault=='clock': row['sim_ns'] -= 1
            if fault=='wall': row['wall_ns'] = 167
            if fault=='state': row['states'][-1] = pin('other')
            if fault=='command': row['command'] = pin('other')
            if fault=='packet': primary['packet'] = pin('other')
            if fault=='image': modify(primary,'front')
            if fault=='delta': call['delta']['front'] = dict(changed=3,max_abs=1,sum_abs=3)
            if fault=='read': call['samples'].pop()
            if fault=='text': modify(primary,'instruction')
            if fault=='more': rows.append(row)
            if fault=='order': rows.reverse()
            if fault=='missing': rows.pop()
            if fault=='tick': call['tick'] = False
            if fault=='score': row['score'] = 1
            if fault=='reset': row['reset'] = pin('other')
            if fault=='state_link': call['state'] = pin('other')
            if fault=='bool': primary['camera_ns'] = True
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                rb.verify(doc,pin(doc))

    def test_pixel_counts_use_int16(self):
        a = bytes(256*256*3)
        b = bytes([255,0,2,4])+a[4:]
        for x,y in ((a,b),(b,a)):
            self.assertEqual(rb.pixels(x,y),dict(changed=2,max_abs=255,sum_abs=261))

    def test_warmup_and_read_count(self):
        env = Mock()
        frame = rb.np.zeros(rb.oc.SHAPE,dtype='uint8')
        frame[:100] = 100
        raw = {k:rb.np.array(v,dtype='float32') for k,v in zip(rb.oc.INPUTS[2:],
               ([1,2,3],[0,0,0,1],[0,0]),strict=True)}
        env.env._get_observations.return_value = raw
        renderer = Mock()
        renderer.render.side_effect = [frame,255-frame]*5
        with patch.object(acquire.reset,'state_digest',return_value='same'):
            for i,n in [(None,2),(0,1),(10,2)]:
                call,latest = acquire.take(env,renderer,'test',raw,i,'same',n)
                self.assertIs(latest,raw)
                self.assertEqual(len(call['samples']),n)
                self.assertEqual(call['delta'] is None,n==1)
        self.assertEqual(env.env._get_observations.call_count,2)
        self.assertEqual(renderer.render.call_count,10)
        with patch.object(acquire.reset,'state_digest',side_effect=['same','different']):
            renderer.render.side_effect = [frame,255-frame]
            with self.assertRaises(ValueError):
                acquire.take(env,renderer,'test',raw,0,'same',1)

    def test_clock_and_applied_motion_without_renderer(self):
        job = self.spec['jobs'][1]
        initial = rb.anchors()[job['label']][1]['reset']
        env = Mock()
        clock = env.sim.data._data
        clock.time = 1.5
        applied = []
        def step(command):
            applied.append(command.tobytes())
            clock.time += .05
            return len(applied),None,None,None
        env.env.step.side_effect = step
        with TemporaryDirectory() as tmp, patch.object(acquire,'take',return_value=({},None)) as take, \
                patch.object(acquire.reset,'state_digest',side_effect=lambda _:pin(len(applied))):
            (Path(tmp)/'numba').mkdir()
            (Path(tmp)/'numba/mock.nbi').touch()
            run = acquire.move(env,None,job,'test',initial,Path(tmp))
            self.assertEqual(b''.join(applied),rb.exercise().tobytes())
            self.assertEqual(run['command'],self.spec['command'])
            self.assertEqual(run['sim_ns'],14_000_000_000)
            self.assertEqual(run['states'],[pin(k) for k in range(1,281)])
            self.assertEqual([(args[4],args[6]) for args,_ in take.call_args_list],
                             [(None,2)]+[(k,2) for k in range(0,280,10)])
            env.env.step.side_effect = lambda _: (None,None,None,None)
            with self.assertRaisesRegex(ValueError,'physical control tick'):
                acquire.move(env,None,job,'test',initial,Path(tmp))

    def test_invalid_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'bad.gz'
            path.write_bytes(gzip.compress(b'{"trials":1,"trials":2}'))
            with self.assertRaises(ValueError): rb.load(path)
        with self.assertRaises(ValueError): rb.verify(self.doc,pin('different'))


if __name__=='__main__':
    unittest.main()
