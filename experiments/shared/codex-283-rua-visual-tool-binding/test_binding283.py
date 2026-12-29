"""Synthetic image and routing fixtures, without live camera or model access."""
from copy import deepcopy
import unittest
import exam283 as e
from exam283 import api,host,worker,pin,sha


def samples():
    refs = []
    for k in (0,1):
        for j,g in enumerate(api.swap.square.GOALS):
            refs.append(dict(slot=k,room=['main','study'][k],scene=str(k),goal=g,semantic=pin(g),order=[1,-1],
                             instruction=f'put the test object at position {j}',keys=[pin([k,j,i]) for i in (0,1)],
                             rgb=[[pin([k,i,cam]) for cam in (0,1)] for i in (0,1)]))
    return refs


class TestTools(unittest.TestCase):
    def test_alias_mirror(self):
        refs = samples()
        questions,mapping = api.design(refs)
        self.assertEqual((len(questions),len(mapping)),(40,64))
        answers = {}
        for (slot,g,menu,kind,k),q in mapping.items():
            tool = api.swap.route(g,1 if (kind=='gray' or k==0) else -1)
            answers[q] = 'ABCD'[api.ALIASES[menu].index(tool)]
        doc = api.card(refs,answers)
        for m in doc['menus'].values():
            self.assertEqual(m['real']['all_eight'],2)
            self.assertEqual(m['gray']['by_goal']['split']['both'],0)
            self.assertEqual(m['gray']['selected_correct'],12)
        self.assertEqual(doc['comparisons']['menu_reversal']['split']['changed'],0)
        self.assertEqual(doc['comparisons']['gray_control']['split']['first_only'],4)
        self.assertIsNone(doc['physical_success'])

    def test_label_bias(self):
        refs = samples()
        q,_ = api.design(refs)
        doc = api.card(refs,dict.fromkeys(q,'B'))
        self.assertEqual(doc['comparisons']['menu_reversal']['split']['changed'],8)
        self.assertEqual(doc['menus']['forward']['real']['by_goal']['split']['both'],0)
        self.assertEqual(worker.choose([1.,2.,2.,0.]),'INVALID')
        with self.assertRaises(ValueError):
            worker.choose([1.,float('nan'),0.,0.])

    def test_input_separation(self):
        plan = e.schedule(samples(),'dev')
        self.assertEqual(pin(worker.profile()),host.PROFILE)
        self.assertEqual(len(plan['requests']),40)
        req = next(x for x in plan['requests'] if x['source'] is None)
        packet = host.materialize(req,())
        q,text,raw = worker.unpack(packet)
        self.assertEqual(q,req['key'])
        self.assertEqual(raw,bytes([127])*(worker.SIZE*2))
        self.assertNotIn('slot',text)
        with self.assertRaises(ValueError):
            host.materialize(dict(req,goal='ap-br'),())
        with self.assertRaises(ValueError):
            worker.unpack(packet[:-1]+b',"goal":"ap-br"}')
        with self.assertRaises(ValueError):
            host.materialize(dict(req,key=pin('other')),())

    def test_no_partial_or_different_questions(self):
        refs = samples()
        with self.assertRaises(ValueError):
            e.schedule(refs,'transfer')
        with self.assertRaises(ValueError):
            api.design(refs[:-1])
        with self.assertRaises(ValueError):
            api.card(refs,{})
        refs[0]['rgb'][1][0] = pin('replacement')
        with self.assertRaises(ValueError):
            api.design(refs)

    def test_gate(self):
        raw = worker.wire(worker.QUESTION,bytes(worker.SIZE*2))
        k,text,_ = worker.unpack(raw)
        c = dict(question=k,prompt=sha(text.encode()),packet=sha(raw),token_digest=pin(0),input_tokens=10,
                 logits=[1.,0.,0.,0.],letter='A',local_ns=20)
        gate = dict(checks=[c,dict(c,local_ns=25)],profile=worker.profile(),anchor=pin(dict(c,local_ns=0)))
        self.assertEqual(host.gate(gate),gate['anchor'])
        bad = deepcopy(gate)
        bad['checks'][1]['logits'][0] = 10.
        with self.assertRaises(ValueError):
            host.gate(bad)
        with self.assertRaises(ValueError):
            host.gate(gate,pin('other'))
