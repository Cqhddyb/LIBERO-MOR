from copy import deepcopy
import unittest

import coverage146 as c


APPLE = c.Example('src','i','pick','apple','original')
CUP = c.Example('src','j','pick','cup','original')
OTHER = c.Example('src','k','pick','apple','swapped')
W = c.digest('weights')


def stage(complete=True,samples=((APPLE,3),),expected=3):
    return c.Stage(stage='controlled update',weights=W,evidence=c.digest('inputs'),
                   complete=complete,samples=samples,expected=expected)


class Semantics(unittest.TestCase):
    def test_scopes_do_not_leak(self):
        x = stage()
        y = x.lookup(OTHER,weights=W)
        self.assertEqual(y['target']['count'],3)
        self.assertEqual(y['target_in_layout']['status'],'absent_in_stage')
        self.assertEqual(y['source_start']['count'],0)
        z = x.lookup(CUP,weights=W)
        self.assertEqual(z['template']['status'],'observed')
        self.assertEqual(z['target']['status'],'absent_in_stage')
        self.assertRaises(ValueError,x.lookup,CUP,weights=c.digest('unrelated run'))

    def test_unknown_is_not_unseen(self):
        x = stage(False,expected=4)
        self.assertEqual(x.lookup(CUP,weights=W)['target'],dict(status='unknown',count=None))
        self.assertEqual(x.lookup(APPLE,weights=W)['target']['status'],'observed')
        self.assertRaises(ValueError,stage,True,expected=4)
        self.assertRaises(ValueError,stage,False,expected=2)
        self.assertRaises(ValueError,stage,samples=[(APPLE,1),(APPLE,2)])
        self.assertRaises(ValueError,stage,samples=[(CUP,0),(APPLE,3)])

    def test_relabel_changes_identity(self):
        self.assertNotEqual(stage().pin,stage(samples=[(CUP,3)]).pin)
        self.assertEqual(stage(samples=[(CUP,1),(APPLE,2)]).pin,stage(samples=[(APPLE,2),(CUP,1)]).pin)
        self.assertRaises(ValueError,c.example,(3,41,'original','A'))
        self.assertRaises(ValueError,c.example,(2,19,'swapped','B'))
        self.assertEqual(c.example((0,45,'swapped','B')).target,c.DEV[2])

    def test_no_temporal_pooling(self):
        self.assertEqual(c.paired([(True,False),(False,True)]),dict(n=2,before=1,after=1,lost=1,gained=1))
        self.assertRaises(ValueError,c.paired,[(True,None)])
        rows = [dict(key=['A1D1',s,t]) for s,t in zip(c.train.SEEDS,[450,450,1200])]
        self.assertRaises(ValueError,c.combine,rows)

    def test_published_coverage(self):
        x = c.build()
        self.assertEqual(c.digest(x),'003e112a10b7c8bc97048f69b806ebd16228b9db46401fe88d8eb45c1fcabba7')
        self.assertEqual(c.json.loads((c.HERE/'coverage.json').read_bytes()),x)
        self.assertEqual((len(x['blocks']),x['boundary']['fitted']),(24,0))
        self.assertIsNone(x['boundary']['object_zero_shot_sr'])
        self.assertEqual(sum(r['first']['n'] for r in x['blocks']),1440)
        for rows in x['by_budget'].values():
            for arm in rows.values():
                self.assertEqual(arm['strict']['before'],arm['strict']['lost'])
        self.assertEqual(x['by_budget']['1200']['A0D1']['first'],
                         dict(n=180,before=34,after=45,lost=32,gained=43))

    def test_sample_stream_must_match(self):
        seed = 60701
        record = dict(exposures=7200,step=450,schedule='0'*64)
        self.assertRaises(ValueError,c.replay_schedule,seed,450,'D0',record)
        record['schedule'] = c.train.schedule_digest(seed,450)
        counts = c.replay_schedule(seed,450,'D0',record)
        self.assertEqual((len(counts),set(n for key,n in counts)),(120,{60}))
        bad = deepcopy(record)
        bad['exposures'] += 1
        self.assertRaises(ValueError,c.replay_schedule,seed,450,'D0',bad)


if __name__=='__main__':
    unittest.main()
