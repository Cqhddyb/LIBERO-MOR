from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import card220 as c
import vla_diag_rua_push_diagnose as api


class Portable(unittest.TestCase):
    def test_fresh_or_extend(self):
        self.assertEqual(api.commitment(),'77fdde8588257d5da316df578a48eaa4a3f1c6a93f3ebb4cc5c1151ac5d66028')
        fresh,_ = api.roster(None)
        self.assertEqual(len(set(fresh['issue'])),192)
        old = dict(plan=c.bank.commitment(),rows=[dict(question=q['question'],packet=q['packet'],answer='CONTINUE')
                                                  for q in c.bank.cells()])
        extension,imported = api.roster(old)
        self.assertEqual(len(extension['issue']),64)
        self.assertTrue(set(imported).isdisjoint(extension['issue']))
        self.assertEqual(set(imported)|set(extension['issue']),set(fresh['issue']))
        old['rows'].pop()
        with self.assertRaises(ValueError):
            api.roster(old)

    def test_transport_fixture(self):
        fixture = c.read(c.HERE/'fixture.json','39a7230d19ef596318c40f0cdca5ea2b767ca42f16da4ede88c2d0624df3c544')
        values = {key:'BOX' if q['kind']==-1 else 'CONTINUE' for key,q in c.schedule()[1].items()}
        self.assertEqual(c.summarize(values),fixture)
        self.assertEqual(fixture['paired']['all']['neither'],32)

    def test_vocabulary(self):
        for key,q in c.frozen()[1].items():
            naming = q['kind']==-1
            right,wrong = ('BOX','WITHDRAW') if naming else ('WITHDRAW','BOX')
            receipt = dict(question=key,packet=c.frozen()[0]['packets'][key])
            self.assertEqual(api.normalize(dict(receipt,answer=wrong),key),'INVALID')
            self.assertEqual(api.normalize(dict(receipt,answer=right.lower()+' '),key),right)
            with self.assertRaises(ValueError):
                api.normalize(dict(receipt,answer=right,private=True),key)

    def test_unconfirmed_reuse(self):
        with self.assertRaisesRegex(ValueError,'same stateless supervisor'):
            api.run(None,None,None,None,prior=Path('x'))

    def test_receipts_required(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            request,_ = api.roster(None)
            c.save(base/'reservation.json',request)
            c.save(base/'answers.json',dict(plan=request['plan'],prior=None,rows=[]))
            with self.assertRaisesRegex(ValueError,'incomplete run'):
                api.score(base)
