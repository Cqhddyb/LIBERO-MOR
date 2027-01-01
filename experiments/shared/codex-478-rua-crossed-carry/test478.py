"""Fake features, motion arrays and receipts only. Do not start a worker."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit478 as fit
import views478 as views
import parity478 as parity
import direct478 as direct
import hybrid478 as hybrid
from fit478 import carry, digest, sha
sys.path.insert(0,str(fit.HERE.parent/'codex-477-rua-carry-entry'))
from test477 import fabricated_job
from test475 import trace


def fake_fit(p):
    data = dict(training=digest(p),config=digest('fake'),heads=[digest(i) for i in range(16)],
                templates=[digest(['fake',i]) for i in range(4)],views=[])
    for d in p['development']:
        i=d['index']
        data['views'].append(dict(key=d['view'],screen=digest(['s',i]),front=digest(['f',i]),reset=digest(['r',i])))
    return data


def fixture(cat, reg, actor):
    chain = {}
    for mode,plan in reg['plans'].items():
        data = dict(plan=digest(plan),units=[])
        for job in plan['jobs']:
            s, = carry.lift.pairs.select(cat,[job['quartet']])
            u = fabricated_job(s,job,trace())
            log = u['trace']
            pair,slot = fit.label(s)
            log['commands'] = actor['heads'][8*pair+4*slot+job['role']]
            log['grants'] = []
            for k,b in enumerate(log['blocks']):
                skill = mode=='hybrid' and k<14
                b.update(writer='skill' if skill else 'direct',skill_ns=int(skill))
                if skill:
                    log['grants'].append(dict(start=10*k,end=10*k+10,limit=10*k+10,reason='completed',
                                              returned=True,remaining=270-10*k,physical_can_act=True))
            delegated = len(log['grants'])
            u['record'].update(wall_ns=200,wait_ns=28+delegated)
            log['camera'].update(requests=56+2*delegated,hits=2*delegated)
            log['replayed'] = digest(carry.lift.contact.host.motion(s,u['record'],log))
            u['attested'] = digest([log['replayed'],u['blocks']])
            data['units'].append(u)
        chain[mode]=data
    return chain


class Matched(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = carry.catalog()
        cls.p = fit.check(cls.cat)
        cls.actor = fake_fit(cls.p)
        cls.reg = parity.release(cls.cat,cls.actor,'pilot')
        cls.ev = fixture(cls.cat,cls.reg,cls.actor)

    def test_ids(self):
        self.assertEqual(len(set(views.identities(self.p))),17)
        rest = parity.release(self.cat,self.actor,'rest',digest('prior'))
        self.assertEqual(rest['order'],self.reg['order'][::-1])
        self.assertEqual(len({j['key'] for v in (self.reg,rest) for p in v['plans'].values() for j in p['jobs']}),32)
        with self.assertRaises(ValueError):
            parity.release(self.cat,self.actor,'rest')

    def test_screen_rejection(self):
        d = self.p['development'][0]
        screen = deepcopy(self.cat['starts'][d['index']]['screen'])
        views.validate_screen(d,screen)
        screen['start']['line_um'][1] *= -1
        with self.assertRaises(ValueError):
            views.validate_screen(d,screen)

    def test_actor_guard(self):
        for kind in ('demo','view','duplicate'):
            actor = deepcopy(self.actor)
            if kind=='demo':actor['heads'][0]=self.p['development'][2]['controls'][1]['commands']
            if kind=='view':actor['views'][0]['front']=self.cat['starts'][4]['screen']['rgb']['agentview']
            if kind=='duplicate':actor['heads'][0]=actor['heads'][5]
            with self.assertRaises(ValueError,msg=kind):
                parity.verify_fit(self.p,actor,self.cat)

    def test_grammar(self):
        for s in self.cat['starts']:
            for j in range(4):
                text = fit.task.generate(s['index'],j)[0]['instruction']
                self.assertEqual(direct.parse(text),(s['index']//2%2,j))
        with self.assertRaises(ValueError):direct.parse(text+' stop')
        with self.assertRaises(ValueError):direct.parse(text.replace('cream cheese','macaroni and cheese'))

    def test_artificial_fit(self):
        p = deepcopy(self.p)
        frames, tapes = {}, {}
        for d in p['development']:
            frames[d['view']] = bytes([d['pair']*100+d['slot']*50+d['index']])*196608
            for c in d['controls']:
                value = (1+8*d['pair']+4*d['slot']+c['role'])/32 + d['index']/4096
                raw = np.full((280,7),value,'<f4').tobytes()
                tapes[c['key']] = raw
                c['commands']=sha(raw)
        asset, info = fit.train_actor(p,frames,tapes)
        self.assertEqual(len(set(info['heads'])),16)
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home/'actor.bin').write_bytes(asset)
            with patch.object(direct,'__file__',str(home/'direct478.py')):
                top,low,brain = hybrid.Policy(),direct.Policy(),direct.Policy()
            for obj in (top,low,brain):obj.reset()
            rgb = np.full((256,256,3),64,np.uint8)
            self.assertEqual(direct.route(rgb,np.stack([direct.feature(rgb)]*2)),0)
            obs = dict(instruction=fit.task.generate(5,3)[0]['instruction'],agentview_image=rgb)
            delivered=[]
            for k in range(28):
                msg = obs if k==0 else {}
                direct_chunk, proposed = brain.predict(msg),top.predict(msg)
                self.assertEqual(proposed is None,k<14)
                w = low.predict(msg) if proposed is None else proposed
                self.assertEqual(w.tobytes(),direct_chunk.tobytes())
                delivered.append(w.tobytes())
            self.assertEqual(sha(b''.join(delivered)),info['heads'][7])
            with self.assertRaises(ValueError):brain.predict({})
            with self.assertRaises(ValueError):direct.unpack(asset[:-1])

    def test_parity(self):
        seals = {k:digest(data) for k,data in self.ev.items()}
        v = parity.audit(self.cat,self.actor,self.reg,self.ev,seals)
        report=parity.summary([v])
        self.assertEqual((report['correct_layout'],report['actual_episodes']),(2,16))
        self.assertEqual(report['transport']['hybrid']['hits'],224)
        self.assertEqual(report['outcomes']['hybrid']['next_direct'],8)
        with self.assertRaises(ValueError):parity.summary([v,v])

    def test_change_one_block(self):
        direct_row,hybrid_row = [self.ev[k]['units'][0] for k in ('direct','hybrid')]
        for field in ('packet','grip','contact','writer','head','signal'):
            h = deepcopy(hybrid_row)
            if field=='packet':h['trace']['blocks'][13]['packet']=digest('other')
            if field=='grip':h['blocks'][14]['grip']=digest('changed')
            if field=='contact':h['trace']['raw']=digest('changed')
            if field=='writer':h['trace']['blocks'][14]['writer']='skill'
            if field=='head':h['trace']['commands']=self.actor['heads'][3]
            if field=='signal':h['record']['signals'][145][0]+=1
            with self.assertRaises(ValueError,msg=field):
                parity.compare_pair(self.actor,self.cat['starts'][4],0,direct_row,h)


if __name__=='__main__':
    unittest.main()
