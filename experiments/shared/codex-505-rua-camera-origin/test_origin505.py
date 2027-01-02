from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_camera_origin as gate


def fixture():
    captures = [dict(id=str(i),session=s,camera=c,tick=t,sha256=x*64)
                for i,(s,c,t,x) in enumerate([('A','front',3,'a'), ('B','front',3,'a'),
                     ('A','front',4,'a'),('A','wrist',3,'b'), ('A','front',3,'a')])]
    requests = [dict(id=r,packet='one',expected='0') for r in ('upper','skill')]
    d = dict(schema=gate.VERSION,captures=captures,requests=requests)
    sig = sha256(json.dumps(d).encode()).hexdigest()
    rec = dict(schema=gate.VERSION,registry_sha256=sig,
               deliveries=[dict(id=r,source='0',sha256='a'*64) for r in ('skill','upper')])
    return d,rec,sig


class Origin(unittest.TestCase):
    def test_correct_shared_capture(self):
        data=gate.audit(*fixture())
        self.assertTrue(data['eligible'])
        self.assertEqual((data['accepted_packets'],data['slots']),(1,2))

    def test_unseen_in_content(self):
        for i,fields in [(1,['session']), (2,['tick']), (3,['camera','sha256']), (4,['capture_id'])]:
            d,r,pin=fixture()
            r['deliveries'][1].update(source=str(i),sha256=d['captures'][i]['sha256'])
            result=gate.audit(d,r,pin)
            self.assertEqual(result['violations'][0]['different'],fields)
            self.assertEqual(result['same_content_wrong_origin'], int(i!=3))
            self.assertEqual(result['rejected_packets'],1)
            self.assertFalse(result['eligible'])

    def test_corruption(self):
        for k in range(10):
            d,r,pin=fixture()
            if k==0: d['captures'][0]['tick']=True
            if k==1: d['requests'].pop()
            if k==2: d['captures'].append(d['captures'][0])
            if k==3: r['deliveries'].append(r['deliveries'][0])
            if k==4: d['requests'][1]['expected']='1'
            if k==5: r['deliveries'][0]['source']='absent'
            if k==6: r['deliveries'][0]['sha256']='d'*64
            if k==7: r['deliveries'][0]['score']=False
            if k==8: r['registry_sha256']='e'*64
            if k==9: r['deliveries']=[]
            with self.subTest(case=k), self.assertRaises(ValueError):
                gate.audit(d,r,pin)

    def test_duplicate_field(self):
        with self.assertRaises(ValueError):
            json.loads('{"session":"a","session":"b"}',object_pairs_hook=gate.unique)
