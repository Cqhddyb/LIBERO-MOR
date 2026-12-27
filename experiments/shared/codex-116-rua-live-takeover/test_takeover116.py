import json
import unittest

import numpy as np

import exam116 as app
from exam116 import control as c, model, sim, wire
from vla_diag_rua_hybrid import Hybrid, INPUTS


class Takeover(unittest.TestCase):
    def test_roster_and_prompt(self):
        app.checked()
        self.assertTrue(set(sim.HELLO['keys']).isdisjoint(x.key for x in sim.PARENTS))
        for i in range(0,32,4):
            a,b,u,v = app.PLAN[i:i+4]
            self.assertEqual([x.fault for x in (a,b,u,v)],[False,True]*2)
            self.assertNotEqual(a.interface,u.interface)
            self.assertEqual((a.init,a.goal,a.switch),(u.init,u.goal,u.switch))
        for k in range(4):
            meta = json.loads(wire.synthetic(k))['meta']
            a,b = [model.prompt(meta,mode) for mode in c.FORMATS]
            self.assertEqual(a.replace('RETRY','[0,0,0,0,0,0,-1]') if k==2 else a,b)
            self.assertEqual('unverified' in a,k>=2)
            if k<2:
                self.assertEqual(a,wire.text(meta))

    def test_distinct_syntax_same_motion(self):
        self.assertEqual(c.decode('RETRY','alias'),c.decode('[0,0,0,0,0,0,-1]','literal'))
        for mode in c.FORMATS:
            self.assertEqual(c.decode('RETRACT',mode), ('RETRACT',None))
        for bad in ('RETRY','[false,0,0,0,0,0,-1]','[0,0,0,0,0,0,1]', '[0,0,0,0,0,0,-1,1]',
                    '[0,0,0,0,0,0,-1] please','[.01,0,0,0,0,0,-1]','[0,0,0,0,0,0,NaN]','[0,0,0,0,0,0,-1.1]'):
            self.assertEqual(c.decode(bad,'literal'),('INVALID',None))
        self.assertEqual(c.decode('[0,0,0,0,0,0,-1]','alias'),('INVALID',None))

    def test_only_after_checked_return(self):
        obs = dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2))))
        calls = []
        h = Hybrid('synthetic',obs,lambda u:calls.append(u) or obs)
        with self.assertRaises(ValueError):
            c.takeover(h,list(c.OPEN))
        for n in (140,100):
            with h.delegate(n,frame=h.tick) as grant:
                for _ in range(n//20):
                    h.submit([[0,0,0,0,0,0,1]]*20,frame=h.tick,lease=grant)
        self.assertEqual(c.placement_log(h.events[-1])['outcome'],'unverified')
        with self.assertRaises(ValueError):
            c.placement_log(dict(h.events[-1],reason='failed'))
        with self.assertRaises(ValueError):
            c.takeover(h,[0,0,0,0,0,0,1])
        self.assertEqual(len(calls),240)
        c.takeover(h,list(c.OPEN))
        self.assertEqual(len(calls),260)
        self.assertEqual(sim.command_hash(calls[240:]),sim.command_hash([c.OPEN]*20))
        with self.assertRaises(ValueError):
            c.takeover(h,list(c.OPEN))

    def test_isolated_policy(self):
        for i,answer in ((0,'RETRY'),(2,'[0,0,0,0,0,0,-1]'),(2,'RETRACT'),(2,'wrong')):
            case = app.PLAN[i]
            word,vector = c.decode(answer,case.interface)
            words = ['PUDDING','BASKET',word,'FAILED']
            history = []
            def peer(reply):
                if type(reply) is dict:
                    history.append(reply['choice'])
                if len(history)==4:
                    return b'{}'
                rgb = np.full((2,256,256,3),len(history),np.uint8)
                return wire.pack(case.meta(history,.5),rgb)
            def infer(packet):
                k,q,mode,text,_ = model.unpack(packet)
                return dict(prompt=app.sha(text.encode()),input_tokens=22,
                    syntax=answer if k==2 and word!='INVALID' else None,reply=dict(
                    choice=words[k],tokens=18 if k==2 else 2,query=q,response='b'*64,ms=.001,
                    vector=vector if k==2 else None))
            result = app.session(i,peer,infer)
            self.assertEqual(history,words)
            self.assertEqual(result['trace']['timing']['simulation_steps'],280)
            self.assertEqual(result['trace']['declaration'],'give_up')
            self.assertFalse(result['trace']['autonomous_success'])


class LiveEvidence(unittest.TestCase):
    def test_complete(self):
        import card116 as card
        r,records = card.checked_data()
        self.assertEqual((r['episodes'],r['cost']['replay_count'],r['cost']['model_calls']),(32,32,128))
        self.assertEqual((r['grants'],r['returned'],r['actionable_returns']),(96,96,64))
        self.assertEqual(r['alias_to_literal']['all']['matched'],16)
        for profile in r['profiles'].values():
            self.assertEqual(profile['normal']['strict']['d'],8)
            self.assertEqual(profile['fault']['strict']['d'],8)
            self.assertEqual(profile['correctly_routed_release_pairs']['eligible']['d'],8)
        self.assertEqual(len({i['row']['key'] for i in records}),32)

    def test_bad_proof(self):
        import card116 as card
        import gzip
        raw = gzip.decompress((app.HERE/'episodes.json.gz').read_bytes())
        for reason in ('missing','handoff','pretend_done','usage','false_writer','wrong_motion','stale'):
            doc = json.loads(raw)
            item = next(r for r in doc['records'][4:] if r['control']['direct'] is not None)
            if reason=='missing':
                doc['records'].pop()
            elif reason=='handoff':
                item['control']['grants'][1]['end'] -= 1
            elif reason=='pretend_done':
                item['control']['log']['outcome'] = 'success'
            elif reason=='usage':
                item['queries'][2]['input_tokens'] += 1
            elif reason=='false_writer':
                item['control']['direct']['writer'] = 'skill'
            elif reason=='wrong_motion':
                item['control']['direct']['applied'] = '0'*64
            else:
                item['row']['online']['decisions'][2]['reused'] = True
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                card.summary(doc)
