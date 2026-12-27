import unittest
import freeze118 as f
from vla_diag_rua_intent import discriminates, grade, retain


class Symmetry(unittest.TestCase):
    def test_complete_interval(self):
        data = [dict(tick=i,target_mask=3,other_finger=False,grip=1,delta_z=.020) for i in range(271,281)]
        self.assertTrue(retain(data))
        for field,val in [('delta_z',.01999),('grip',-1),('other_finger',True),('target_mask',1)]:
            self.assertFalse(retain(data[:1]+[dict(data[1],**{field:val})]+data[2:]))
        for bad in (data[:-1],data[::-1],[dict(data[0],delta_z=float('nan'))]+data[1:]):
            with self.assertRaises(ValueError):
                retain(bad)

    def test_asymmetry_not_a_test(self):
        table = dict(direct=dict(release=True,retain=False),delegate=dict(release=False,retain=False))
        self.assertFalse(discriminates(table))
        with self.assertRaises(ValueError):
            grade(table,{})
        table['delegate']['retain'] = True
        self.assertTrue(discriminates(table))
        answers = dict(direct=dict(release='A',retain='B'),delegate=dict(release='B',retain='A'))
        self.assertTrue(all(all(row.values()) for row in grade(table,answers).values()))
        answers['delegate']['retain'] = 'B'
        self.assertFalse(grade(table,answers)['delegate']['retain'])


class Packets(unittest.TestCase):
    def test_crossed_schedule(self):
        import exam118 as e
        doc,_ = e.checked()
        self.assertEqual(sum(t['discriminates'] for t in doc['tables']),6)
        self.assertEqual(len(doc['jobs']),24)
        for index in range(6):
            jobs = [j for j in doc['jobs'] if j['index']==index]
            self.assertEqual(len({j['query'] for j in jobs}),1)
            self.assertEqual(len({j['prompt'] for j in jobs}),4)
            self.assertEqual({(j['first'],j['intent']) for j in jobs},
                             {(first,intent) for first in e.ACTIONS for intent in e.INTENTS})

    def test_newest_instruction_only(self):
        import exam118 as e
        sample = e.model.wire.synthetic(2)
        a,b = [e.model.unpack(e.model.pack(sample,name,'direct')) for name in e.INTENTS]
        self.assertEqual(a[0],b[0])
        self.assertEqual(a[2].tobytes(),b[2].tobytes())
        self.assertEqual(a[1].replace(e.model.REQUESTS['release'],e.model.REQUESTS['retain']),b[1])
        self.assertNotIn('RETRY',a[1])
        self.assertNotIn('RETRACT',a[1])


class Published(unittest.TestCase):
    def test_complete(self):
        import card118 as c
        r = c.check()
        self.assertEqual((r['fresh_calls'],r['new_agent_episodes']),(24,0))
        self.assertEqual(r['observed']['all_four']['d'],6)
        for b in r['baselines'].values():
            self.assertEqual(b['individual']['n'],12)
            self.assertEqual(b['all_four']['n'],0)

    def test_modified_query_ledger(self):
        import card118 as c
        raw = (c.HERE/'decisions.json').read_bytes()
        spec,_ = c.e.checked()
        for reason in ('wrong_request','cost','duplicate','missing','bad_button'):
            doc = c.json.loads(raw)
            records = doc['records']
            if reason=='wrong_request':
                records[4]['reply']['request'] = 'a'*64
            elif reason=='cost':
                records[4]['reply']['tokens'] = 13
            elif reason=='duplicate':
                records[5] = records[4]
            elif reason=='missing':
                records.pop()
            else:
                records[4]['reply']['button'] = 'C'
            with self.subTest(reason=reason),self.assertRaises(ValueError):
                c.summary(spec,doc)
