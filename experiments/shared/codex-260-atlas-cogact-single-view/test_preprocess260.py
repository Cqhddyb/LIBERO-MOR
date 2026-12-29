"""Fixture tests only: no model, tokenizer, source tree or simulation required."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import preprocess260 as p


def fixture():
    def row(m):
        t,j = m['text'],m['image']
        s = 1 if j else -1
        return dict(m,ids=p.pin(['text',t]),pixels=p.pin(['pixels',j]),bf16=p.pin(['bf16',j]),
                    count=17+t,marker=3,roundtrip=True,shape=[1,3,336,336],corners=[1,1,s,-1,-1,-s])
    return [row(m) for m in p.manifest()['rows']]


class InputParity(unittest.TestCase):
    def test_recorded_preprocessing(self):
        import read_inputs260 as reader
        plan = p.manifest()
        actual = json.loads((HERE/'inputs.json').read_bytes())
        self.assertEqual(reader.check(plan,actual),p.validate(actual['rows']))
        # Pairwise invariance alone would accept a consistent swap of both token IDs.
        swapped = deepcopy(actual)
        for r in swapped['rows']:
            r['ids'] = actual['rows'][2*(1-r['text'])]['ids']
        swapped['summary'] = p.validate(swapped['rows'])
        with self.assertRaisesRegex(ValueError,'different receipts'):
            reader.check(plan,swapped)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            json.loads('{"role":1,"role":2}',object_pairs_hook=reader.unique)

    def test_wire_and_orientation(self):
        packets = p.host_packets()
        self.assertEqual(packets[:4],packets[4:])
        self.assertEqual(len(set(packets)),4)
        self.assertEqual(p.pin(p.manifest()),p.PLAN)
        for blob,(_,t,j) in zip(packets,p.KEYS,strict=True):
            text,rgb = p.decode(blob,t,j)
            self.assertEqual(text,p.TEXT[t])
            self.assertEqual(rgb[0,0].tolist(),[255,255,j*255])
            self.assertEqual(rgb[-1,-1].tolist(),[0,0,255-j*255])
            for other in (blob+b'grant',p.packet(1-t,j),p.packet(t,1-j),blob[:-1]):
                with self.assertRaises(ValueError):
                    p.decode(other,t,j)

    def test_unexpected_media_not_read(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(p.os.environ,{
                'CUDA_VISIBLE_DEVICES':'','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'}):
            root = Path(folder).resolve()
            for f in (*p.FILES,'unexpected'):
                (root/f).touch()
            with patch.object(p.adapter,'sha',side_effect=AssertionError('opened before allowlist')):
                with self.assertRaisesRegex(ValueError,'allowlist'):
                    p.prepare(root,root,[])

    def test_isolation_required(self):
        with patch.dict(p.os.environ,{'CUDA_VISIBLE_DEVICES':'0'}):
            with self.assertRaisesRegex(ValueError,'offline CPU'):
                p.prepare(None,None,[])

    def test_partial_unbound_mixed_results(self):
        base = fixture()
        self.assertIsNone(p.validate(base)['score'])
        for rows in (base[:-1],base[::-1],base[:4]*2):
            with self.assertRaises(ValueError):
                p.validate(rows)
        for k,v in dict(role='direct',text=False,image=1,packet=base[1]['packet'],marker=True,count=20,
                        pixels=0,bf16=base[0]['pixels'],ids=p.pin(['extra']),corners=[-1,-1,1,1,1,-1],
                        roundtrip=1,shape=[True,3,336,336],task_id=1).items():
            rows = deepcopy(base)
            rows[4][k] = v
            with self.subTest(field=k),self.assertRaises(ValueError):
                p.validate(rows)

    def test_missing_contrast_and_shifted_marker(self):
        for k in ('ids','pixels','bf16','marker'):
            rows = fixture()
            for r in rows:
                r[k] = r['text']+2 if k=='marker' else rows[0][k]
            with self.subTest(missing=k),self.assertRaises(ValueError):
                p.validate(rows)
        for k in ('pixels','ids','bf16'):
            rows = fixture()
            for r in rows:
                r[k] = p.pin([k,r['role'],r['text'],r['image']])
            with self.subTest(leak=k),self.assertRaises(ValueError):
                p.validate(rows)


if __name__=='__main__':
    unittest.main()
