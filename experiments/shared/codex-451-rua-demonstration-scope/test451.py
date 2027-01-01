"""Public records and synthetic manifests only; neither simulation nor model execution."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_lift_scope as api
from vla_diag_rua_lift_scope import lift,digest,read


class Scope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = lift.catalog()
        cls.base = HERE.parent/'codex-450-rua-mixed-transport'
        cls.p = read(cls.base/'release.json')['plans']['C']
        cls.ev = lift.ref.ref.read(cls.base/'C.json.gz')

    def ledger(self, i, *roles):
        s, = [x for x in self.cat['starts'] if x['index']==i]
        return dict(version=api.VERSION,actor=digest(self.p['actor']),stage='fixture',evidence=digest('source'),
                    complete=True,expected=len(roles),samples=[dict(request=s['requests'][j],count=1) for j in roles])

    def enroll(self,book):
        return api.enroll(self.cat,self.p,digest(self.p),book,digest(book) if book else None)

    def test_priority(self):
        for i,groups in [(14,[0,1,1,1]),(10,[2,3,4,4]),(9,[5,5,5,5])]:
            a = self.enroll(self.ledger(i,0))
            self.assertEqual([r['group'] for r in a['rows']],[api.CLASSES[k] for k in groups])
            self.assertEqual(a['rows'][0]['surface'],'observed' if i==14 else 'absent')
        entry = self.enroll(self.ledger(10,0))['rows'][2]
        self.assertEqual((entry['source_counts']['present'],entry['source_counts']['target']),(1,0))

    def test_missing(self):
        a = self.enroll(None)
        self.assertTrue(all(r['group']==r['surface']=='unknown' and set(r['source_counts'].values())=={None}
                            for r in a['rows']))
        card = api.score(self.cat,self.p,digest(self.p),None,None,a,digest(a),self.ev,digest(self.ev))
        self.assertEqual(card['by_overlap']['unknown']['strict'],4)
        self.assertIsNone(card['by_overlap']['absent_from_library']['strict'])

    def test_partial(self):
        a = self.enroll(dict(self.ledger(14,0),complete=False,expected=4))
        self.assertEqual([r['group'] for r in a['rows']],['same_request']+['unknown']*3)
        self.assertIsNone(a['rows'][1]['source_counts']['goal'])
        self.assertEqual(a['rows'][1]['source_counts']['target'],1)

    def test_bad_book(self):
        b = self.ledger(10,0)
        for bad in (dict(expected=2),dict(actor=digest('other')),dict(complete=1),dict(stage=''),
                    dict(samples=b['samples']*2,expected=2),dict(evidence='0'*64),
                    dict(samples=[dict(request='unknown',count=1)]),
                    dict(samples=[dict(b['samples'][0],count=True)])):
            with self.assertRaises(ValueError):
                self.enroll(dict(b,**bad))
        with self.assertRaises(ValueError):
            api.enroll(self.cat,self.p,digest(self.p),b,digest('wrong'))

    def test_posthoc_assignment(self):
        ledger = self.ledger(10,0)
        a = self.enroll(ledger)
        altered = deepcopy(a)
        altered['rows'][0]['group'] = 'absent_from_library'
        for pin in (digest(a),digest(altered)):
            with self.assertRaises(ValueError):
                api.score(self.cat,self.p,digest(self.p),ledger,digest(ledger),altered,pin,self.ev,digest(self.ev))

    def test_history(self):
        doc = api.examples()
        self.assertEqual(digest(doc),'62c9af9b1ebac5bb5f54662774f6af47876c89abe5d7005833c6d05b907e23e0')
        self.assertEqual([x['card']['total']['strict'] for x in doc.values()],[0,4,4])
        self.assertEqual(len({r['request'] for x in doc.values() for r in x['card']['rows']}),8)


if __name__=='__main__':
    unittest.main()
