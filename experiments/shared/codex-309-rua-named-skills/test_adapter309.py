import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import adapter309 as a
import read309 as r


class Portable(unittest.TestCase):
    def test_demo(self):
        self.assertEqual(a.demo(),dict(actions=['wait','basket'],synthetic=True,physics=False,score=None))

    def test_foreign_or_wrong_stage(self):
        image = bytes(a.skills.SIZE)+b'x'*a.skills.SIZE
        text = a.skills.prompt('put the soap in the basket',a.skills.FIELDS[1])
        packet = a.wire.payload(text,image)
        with self.assertRaises(ValueError):
            a.respond(packet,lambda *_:'wait')
        answer = a.respond(packet,lambda *_:'INVALID')
        key = r.app.v1.read_next_question(packet)
        self.assertEqual(a.wire.parse_reply(answer,key),'INVALID')
        with self.assertRaises(ValueError):
            a.wire.parse_reply(answer,a.pin('different'))

    def test_saved_route_join(self):
        # Put actual concurrent routes into host order only for this test of the serial reader.
        doc = r.read('dev.json.gz')
        rows = doc['submission']['records']
        index = {(e['index'],e['field']):{k:v for k,v in e.items() if k!='index'} for e in doc['routes']}
        events = [index[row['index'],d['field']] for row in rows for d in row['receipt']['decisions']]
        self.assertEqual(a.verify(rows,events)['questions'],24)
        for wrong in (events[::-1],events[1:],events+events[:1]):
            with self.assertRaises(ValueError):
                a.verify(rows,wrong)
        altered = copy.deepcopy(events)
        altered[0]['action']='wait'
        with self.assertRaises(ValueError):
            a.verify(rows,altered)

    def test_incomplete_not_full(self):
        auth = r.order('dev')
        rows = r.read('dev.json.gz')['submission']
        self.assertEqual(r.tail_score(rows,auth)['full_score'],None)
        with self.assertRaises(ValueError):
            r.app.score(rows,r.pin(auth['plan']))
        with self.assertRaises(ValueError):
            r.tail_score(dict(rows,records=rows['records'][::-1],digest=r.pin(rows['records'][::-1])),auth)


if __name__=='__main__':
    unittest.main()
