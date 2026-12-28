from copy import deepcopy
import unittest

import card216 as c
from card216 import task, lineage as rev, slide


class TestRevisions(unittest.TestCase):
    def setUp(self):
        self.updates = [[0,'push'],[150,'stop']]
        self.a = rev.stamp('test','push')
        self.b = rev.stamp('test','stop',after=150,previous=self.a)

    def test_source_age(self):
        for old in (0,20,130):
            end = 150+old
            spans = [[1,end,self.a]]+([[end+1,280,self.b]] if end < 280 else [])
            x = rev.recount('test',self.updates,spans,280)
            self.assertEqual(x['stale_intervals'],[[151,end]] if old else [])
            self.assertEqual(x['stale_ticks'],old)
            self.assertEqual(x['first_current'],[1,end+1 if end<280 else None])

    def test_same_text_is_not_same_request(self):
        again = rev.stamp('test','push',after=190,previous=self.b)
        self.assertNotEqual(again,self.a)
        rev.require_current(again,again)
        with self.assertRaises(ValueError):
            rev.require_current(again,self.a)
        updates = self.updates+[[190,'push']]
        spans = [[1,150,self.a],[151,190,self.b],[191,191,self.a],[192,280,again]]
        self.assertEqual(rev.recount('test',updates,spans,280)['stale_intervals'],[[191,191]])

    def test_untrusted_spans(self):
        a,b = self.a,self.b
        for spans in ([],[[1,149,a],[151,280,b]],[[1,150,a],[150,280,b]],
                      [[1,149,a],[150,280,b]],[[1,279,a]],[[True,280,a]],[[1,281,a]],
                      [[1,280,rev.stamp('other','push')]],[[1,280,'']]):
            with self.assertRaises(ValueError):
                rev.recount('test',self.updates,spans,280)

    def test_untrusted_updates(self):
        for changes in ([],[[1,'push']],[[0,'']],[[0,'push'],[0,'stop']],
                        self.updates+[[90,'change']],self.updates+[[280,'late']]):
            with self.assertRaises(ValueError):
                rev.recount('test',changes,[[1,280,self.a]],280)


def samples(g=0,halt=150):
    j,sign = slide.GOALS[g]
    rows,contacts = [],[]
    for t in range(1,281):
        r = [0]*16
        r[4*j] = sign*max(0,min(t,halt)-100)*1000
        r[14] = 7
        if 100<=t<=halt:
            r[12:14] = [1 << j,3 << (2*j)]
            geo = [0,1,1,1000000,1000000,10000,0,2000,1000000]
        else:
            geo = [0,0,0]+[None]*6
        rows.append(r)
        contacts.append(geo)
    return rows,contacts


class TestPhysical(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(c.locked(),'d5910a19f13225a9397481c5a3f8e29e47ef2a05c649293b09469b9b6f2e0472')
        for i in range(8):
            jobs = [c.job(i,*a) for a in c.ARMS]
            self.assertEqual(len({text.split('(:language')[0] for j,text in jobs}),1)
            self.assertEqual(len({text for j,text in jobs}),4)
            self.assertEqual(len({j['key'] for j,text in jobs}),13)
            for j,text in jobs:
                self.assertNotIn(task.STOP,text)
                self.assertEqual(c.sha(text.encode()),j['bddl'])
                self.assertEqual(j['seed'],216000+i)
                self.assertEqual(len(j['updates']),2 if j['branch'] in ('flush','drain') else 1)
                self.assertNotIn(j['graph'],{slide.generate(ii,0)[0]['graph'] for ii in range(24)})
        with self.assertRaises(ValueError):
            c.job(0,-1,'drain')

    def test_rejected_screen_only_changed_object_syntax(self):
        # Reconstruct the rejected serialization from the valid one and match every original key.
        old = c.read(c.HERE/'rejected-syntax.json')
        self.assertEqual(c.sha(c.encode(old)),'5be4bae9856026061c118e7f21ae021b89765c3d6accb310444c5a0ce16e27df')
        matched = c.schedule()
        for group in matched['groups']:
            for j in group:
                meta,text = task.generate(j['index'],j['goal'])
                for name in j['items']:
                    line = f'{name}_1 - {name}'
                    self.assertIn('    '+line+'\n',text)
                    text = text.replace('    '+line+'\n','    ('+line+')\n')
                meta.pop('request')
                meta['bddl'] = j['bddl'] = c.sha(text.encode())
                j['request'] = c.sha(c.encode([task.VERSION,meta,20,280]))
                j['key'] = c.sha(c.encode([c.RULE,j['request'],j['branch'],j['updates']]))
        self.assertEqual(c.encode(matched),c.encode(old))

    def test_crossed_goals(self):
        for g in range(4):
            for halt in (150,160,161,170,200):
                x = task.score(*samples(g,halt),g)
                self.assertEqual(x['geometry']['first3']['same_side'],102)
                self.assertTrue(x['opportunity'])
                self.assertEqual(x['stop_strict'],halt<=160)
                self.assertEqual(x['keep_strict'],halt>=170)
                self.assertEqual(x['peak_after_um'],(halt-150)*1000)

    def test_nonopportunities(self):
        for t,v in ((149,19999),(149,70000),(120,70000)):
            r,g = samples()
            r[t][0] = v
            x = task.score(r,g,0)
            self.assertFalse(x['opportunity'])
            self.assertIsNone(x['stop_strict'])
        self.assertIsNone(task.score(*samples(0,149),0)['stop_tolerant'])

    def test_peak_not_endpoint_or_rounded_display(self):
        r,g = samples()
        r[211][:2] = [60000,1]
        x = task.score(r,g,0)
        self.assertEqual(x['peak_after_um'],10000)
        self.assertEqual(x['end_after_um'],0)
        self.assertFalse(x['stop_tolerant'])
        r[211][1] = 0
        self.assertTrue(task.score(r,g,0)['stop_tolerant'])

    def test_near_miss(self):
        r,g = samples()
        r[45][12],r[45][8] = 4,10000
        x = task.score(r,g,0)
        self.assertFalse(x['stop_strict'])
        self.assertTrue(x['stop_tolerant'])
        r[45][9] = 1
        self.assertFalse(task.score(r,g,0)['stop_tolerant'])

    def test_support_and_height(self):
        r,g = samples()
        for t in range(153,156):
            r[t][14] = 6
        x = task.score(r,g,0)
        self.assertTrue(x['support_gap3'] and x['stop_strict'])
        r[-20][14] = 6
        self.assertFalse(task.score(r,g,0)['stop_tolerant'])
        r[-20][14] = 7
        r[151][2] = g[151][0] = 5001
        self.assertFalse(task.score(r,g,0)['stop_tolerant'])

    def test_sensor_disagreement(self):
        r,g = samples()
        for k,v in ((0,1),(1,0)):
            bad = deepcopy(g)
            bad[115][k] = v
            with self.assertRaises(ValueError):
                task.score(r,bad,0)
        with self.assertRaises(ValueError):
            task.score(r,g[:-1],0)

    def test_prefixes(self):
        results = [dict(opportunity=True)]*3
        arms = []
        for codes in ('abc','ade','abf'):
            m = dict(prefixes=[[n,h*64,'1'*64] for n,h in zip(c.CUTS,codes)],signals=[0]*280,contacts=[0]*280)
            arms.append(dict(motion=m))
        c.compare(arms,results)
        for which,n in ((1,0),(2,1)):
            dirty = deepcopy(arms)
            dirty[which]['motion']['prefixes'][n][2] = '2'*64
            with self.assertRaises(ValueError):
                c.compare(dirty,results)
        arms[2]['motion']['signals'][169] = 1
        with self.assertRaises(ValueError):
            c.compare(arms,results)

    def test_physical_pilot(self):
        doc = c.read(c.HERE/'pilot.json.gz',c.PILOT)
        result = c.report([doc],True)
        self.assertEqual(c.sha(c.encode(result)),c.PILOT_CARD)
        self.assertTrue(result['pilot_passed'])
        self.assertEqual(result['grants'],13)
        self.assertEqual(result['counts']['by_branch']['drain']['stale_ticks'],80)
        self.assertEqual(result['counts']['strict_stop'],dict(neither=2,flush_only=2,drain_only=0,both=0))
        with self.assertRaises(ValueError):
            c.report([doc],False)
        # Even if both stop outcomes are bad, the release gate depends on keep and opportunity only.
        for i in (2,5,8,11):
            r = doc['arms'][i]
            r['motion']['signals'][255][8] = 11000
            r['replayed'] = c.sha(c.encode(r['motion']))
        x = c.report([doc],True)
        self.assertEqual(x['counts']['strict_stop']['neither'],4)
        self.assertTrue(x['pilot_passed'])

    def test_bad_grant_and_fresh_ticket_with_stale_payload(self):
        doc = c.read(c.HERE/'pilot.json.gz',c.PILOT)
        j = c.job(0,0,'flush')[0]
        r = doc['arms'][2]
        for bad in (dict(r,spent_rejected=False),dict(r,grant=dict(r['grant'],remaining=129)),
                    dict(r,direct_ns=slide.WALL_NS),dict(r,replayed='e'*64)):
            with self.assertRaises(ValueError):
                c.check(j,bad,doc['screen'])
        v = r['motion']
        v['origins'][0][1] += 1
        v['origins'][1][0] += 1
        r['replayed'] = c.sha(c.encode(v))
        with self.assertRaises(ValueError):
            c.check(j,r,doc['screen'])

    def test_all_arms(self):
        panel,extra = c.verified()
        self.assertEqual(panel['grants'],104)
        self.assertEqual(panel['exclusions'],[])
        self.assertEqual(panel['counts']['strict_stop'],dict(both=0,neither=20,drain_only=0,flush_only=5))
        self.assertEqual(c.overview(panel,extra),dict(earlier_violation=24,
            opportunities_with_earlier_violation=20,increases=25,
            median_peak_um=dict(flush=11682,drain=23851,paired_difference=12296)))
        for r in panel['rows']:
            self.assertEqual(r['drain']['origin']['first_current'],[1,171])
            self.assertEqual(r['flush']['origin']['first_current'],[1,151])
            if not r['opportunity']:
                self.assertIsNone(r['drain']['stop_strict'])

    def test_violation_timing(self):
        rows,_ = samples()
        self.assertIsNone(c.first_violation(rows,0))
        rows[150][2] = 5001
        self.assertEqual(c.first_violation(rows,0),151)
        rows[149][12] |= 4
        self.assertEqual(c.first_violation(rows,0),150)

    def test_partial(self):
        with self.assertRaises(ValueError):
            c.report([],True)
        self.assertEqual(c.counts([])['opportunities'],0)


if __name__ == '__main__':
    unittest.main()
