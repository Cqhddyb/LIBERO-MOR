"""Synthetic commands and receipts, without loading a simulator or actor process."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bank480 as bank
import audit480 as reader
from bank480 import HERE, ROUTES, carry, digest, sha
sys.path.insert(0,str(HERE.parent/'codex-477-rua-carry-entry'))
from test477 import fabricated_job
from test475 import trace


def commands(n):
    raw = np.linspace(0.01,0.87,num=280*7,dtype='<f4').reshape(280,7)*(n+1)/10
    raw[::2,6]*=-1
    return raw.astype('<f4').tobytes()


def artificial(cat,reg):
    data={}
    for mode,p in reg['plans'].items():
        ev=dict(plan=digest(p),units=[])
        for x,j in zip(reg['rows'],p['jobs'],strict=True):
            start,=carry.lift.pairs.select(cat,[j['quartet']])
            seq=trace(j['role']//2,count=150)
            u=fabricated_job(start,j,seq)
            t=u['trace']
            ref=x['endpoint' if mode=='endpoint' else 'full']
            t.update(commands=ref['commands'],grants=[])
            u['blocks'][14].update(applied=ref['switch_block'],axes=ref['switch_axes'],grip=x['grip'])
            t['blocks'][14].update(applied=ref['switch_block'],selected=ref['switch_block'])
            for k,b in enumerate(t['blocks']):
                skill=mode!='direct' and k<14
                b.update(writer='skill' if skill else 'direct',skill_ns=int(skill))
                if skill:
                    t['grants'].append(dict(start=10*k,end=10*k+10,limit=10*k+10,reason='completed',
                                            returned=True,remaining=270-10*k,physical_can_act=True))
            n=len(t['grants'])
            u['record'].update(wall_ns=200,wait_ns=28+n)
            t['camera'].update(requests=56+2*n,hits=2*n)
            t['replayed']=digest(carry.lift.contact.host.motion(start,u['record'],t))
            u['attested']=digest([t['replayed'],u['blocks']])
            ev['units'].append(u)
        data[mode]=ev
    return data


class Loaded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat=carry.catalog()
        with patch.object(bank,'authorized_tape',side_effect=[commands(k) for k in range(8)]):
            cls.blob,cls.reg=bank.build(None,cls.cat)
        cls.ev=artificial(cls.cat,cls.reg)

    def test_cast_and_band(self):
        raw=commands(0)
        native,last=[np.frombuffer(x,'<f4').reshape(280,7) for x in bank.transform(raw)]
        source=np.frombuffer(raw,'<f4').reshape(280,7)
        self.assertEqual(native[:,:6].tobytes(),source[:,:6].astype('<f2').astype('<f4').tobytes())
        for x in (native,last):self.assertEqual(x[:,6].tobytes(),source[:,6].tobytes())
        self.assertEqual(np.where((native!=last).any(axis=1))[0].tolist(),list(range(140,149)))
        self.assertTrue((last[140:150,:6]==native[149,:6]).all())
        for bad in (raw[:-1],bytes(7840),b'\xff'*7840):
            with self.assertRaises(ValueError):bank.transform(bad)

    def test_rendered_adapter_with_fake_bytes(self):
        for mode in ROUTES:
            scope={'__file__':str(HERE/'not-issued.py')}
            exec(compile(bank.actor(mode),'fixture','exec'),scope)
            obj=scope['Policy']()
            with patch.object(Path,'read_bytes',return_value=self.blob):obj.reset()
            def ask(j):return obj.predict({'instruction':bank.task.generate(0,j)[0]['instruction']})
            blocks=[ask(0) for _ in range(28)]
            offset=0 if mode=='direct' else 14
            self.assertEqual([b is None for b in blocks],[i<offset for i in range(28)])
            expected=bank.transform(commands(0))[int(mode=='endpoint')]
            self.assertEqual(b''.join(t.tobytes() for t in blocks[offset:]),expected[offset*280:])
            with self.assertRaises(ValueError):ask(0)
            with patch.object(Path,'read_bytes',return_value=self.blob):obj.reset()
            ask(0)
            with self.assertRaises(ValueError):ask(1)

    def test_full_join(self):
        actual=reader.audit(self.reg,self.ev,{k:digest(v) for k,v in self.ev.items()})
        self.assertEqual((actual['writer_parity'],actual['loaded']['n']),(8,8))
        self.assertIsNone(actual['policy_score'])
        self.assertIn('8/8',reader.text_card(actual))
        with self.assertRaises(ValueError):reader.audit(self.reg,self.ev,{})

    def test_reject_history_and_late_drift(self):
        for error in ('sensor','contact','grip','suffix','wrong_owner','early'):
            h=self.ev['hybrid']['units'][0]
            e=deepcopy(self.ev['endpoint']['units'][0])
            if error=='sensor':e['trace']['blocks'][14]['packet']=digest('different')
            if error=='contact':e['record']['signals'][139][0]+=1
            if error=='grip':e['blocks'][27]['grip']=digest('g')
            if error=='suffix':e['blocks'][27]['axes']=digest('a')
            if error=='wrong_owner':e['trace']['blocks'][13]['writer']='direct'
            if error=='early':e['blocks'][12]['axes']=digest('changed')
            with self.assertRaises(ValueError,msg=error):reader.paired_change(h,e,0)

    def test_bound_orders_and_content(self):
        for field in ('order','source','band'):
            r=deepcopy(self.reg)
            if field=='order':r['order'].reverse()
            if field=='source':r['rows'][0]['source']=digest('changed')
            if field=='band':r['rows'][1]['endpoint']=r['rows'][1]['full']
            with self.assertRaises(ValueError,msg=field):bank.verify_plan(self.cat,r)
        x=deepcopy(self.reg['rows'][0])
        x['grip']=digest('changed')
        with self.assertRaises(ValueError):reader.check_delivery(x,self.ev['hybrid']['units'][0],'hybrid')

    def test_no_opportunities(self):
        doc=reader.counts([])
        self.assertEqual(doc['n'],0)
        self.assertIsNone(doc['profiles']['hybrid']['post_switch']['high_loss_rate'])


if __name__=='__main__':unittest.main()
