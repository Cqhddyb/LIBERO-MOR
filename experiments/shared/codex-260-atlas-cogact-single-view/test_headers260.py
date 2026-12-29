"""No checkpoint required. Test shape consistency independently of payload authenticity."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import headers260 as h


def pack(data):
    raw = json.dumps(data,separators=(',',':')).encode()
    return struct.pack('<Q',len(raw))+raw


class Headers(unittest.TestCase):
    spec = {'a':[2,3],'b':[3]}
    data = dict(a=dict(shape=[2,3],dtype='BF16',data_offsets=[0,12]),
                b=dict(shape=[3],dtype='BF16',data_offsets=[12,18]))

    def test_header_boundary(self):
        raw = pack(self.data)
        stream = BytesIO(raw+b'X'*18)
        self.assertEqual(h.read_header(stream,len(raw)+18),raw)
        self.assertEqual(stream.tell(),len(raw))
        self.assertEqual(h.shard(raw,len(raw)+18,self.spec),18)
        with self.assertRaises(ValueError):
            h.read_header(BytesIO(raw[:-1]),len(raw)+18)

    def test_same_lengths_cannot_hide_swap(self):
        for key,v in [('shape',[3,2]),('shape',[2.,3]),('dtype','F16'),('data_offsets',[2,14]),
                      ('data_offsets',[0,14])]:
            data = deepcopy(self.data)
            data['a'][key] = v
            raw = pack(data)
            with self.assertRaises(ValueError):
                h.shard(raw,len(raw)+18,self.spec)

    def test_overlap_gap_or_extra_byte(self):
        for offset in (11,13):
            data = deepcopy(self.data)
            data['b']['data_offsets'] = [offset,offset+6]
            raw = pack(data)
            with self.assertRaises(ValueError):
                h.shard(raw,len(raw)+offset+6,self.spec)
        raw = pack(self.data)
        with self.assertRaises(ValueError):
            h.shard(raw,len(raw)+19,self.spec)
        with self.assertRaises(ValueError):
            h.parse(b'{"a":1,"a":2}')

    def test_frozen_layout(self):
        shapes = h.shapes(h.CONFIG)
        rec = h.parse((h.HERE/'headers.json').read_bytes())
        self.assertEqual(h.pin(rec),'0b278d2b8fb9bd71d24ae4146ce9144426f3edf224df1407e0e67d61cb350ae6')
        self.assertEqual((len(shapes),h.pin(shapes)),(rec['tensors'],rec['shapes']))
        self.assertEqual(sum(map(h.prod,shapes.values())),rec['elements'])
        self.assertEqual(sum(v['payload_bytes'] for v in rec['shards'].values()),rec['payload_bytes'])
        self.assertFalse(rec['loaded'] or rec['payload_read'] or rec['policy_calls'])
        for k,v in [('vocab_size',151921),('chunk_size',17),('action_dim',6),('mm_hidden_size',3584)]:
            with self.assertRaises(ValueError):
                h.shapes(dict(h.CONFIG,**{k:v}))


if __name__=='__main__':
    unittest.main()
