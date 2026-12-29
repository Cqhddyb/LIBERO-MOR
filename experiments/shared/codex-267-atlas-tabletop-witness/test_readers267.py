"""Check cross-reader parity and reject swapped starts, partial groups and one-way credit."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import card267 as card
import independent267 as ind


class Readers(unittest.TestCase):
    def test_pilot(self):
        data = ind.load(HERE/'pilot.json')
        a,b = card.aggregate(data),ind.verify(False)
        self.assertEqual(a['verdicts'],b['verdicts'])
        self.assertEqual(b['summary']['witnessed_slots'],list(range(4)))
        self.assertIsNone(a['summary'])
        self.assertIsNone(a['camera_intersection'])
        for truncated in [data[:-1],data+data[:1],data[::-1],data*2]:
            with self.assertRaises(ValueError):
                card.aggregate(truncated)

    def test_rebind(self):
        jobs = ind.load(HERE/'plan.json.gz')['jobs']
        plan = ind.load(ind.SOURCE/'plan.json')
        cpu = ind.load(ind.SOURCE/'cpu.json.gz')
        for k,v in [('slot',54),('trace',jobs[2]['trace']),('scene',jobs[0]['scene'].replace('main','floor')),
                    ('request',jobs[1]['request']),('reset',jobs[2]['reset'])]:
            bad = [dict(jobs[0],**{k:v})]+jobs[1:]
            with self.assertRaises(ValueError):
                ind.bind(bad,plan,cpu)

    def test_one_way_stays_unpaired(self):
        jobs,_ = card.run.plan.locked()
        docs = ind.load(HERE/'pilot.json')
        flags = [ind.count(i,jobs[i],d) for i,d in enumerate(docs)]
        row = deepcopy(docs[1])
        row['physical']['events'][1][2] = None
        row['replay'] = ind.digest(row['physical'])
        flags[1] = ind.count(1,jobs[1],row)
        self.assertEqual(flags[1],card.run.inspect(1,row))
        report = ind.groups(jobs[:8],flags,{})
        self.assertEqual(report['all']['witnessed'],7)
        self.assertEqual(report['balanced_requests'],6)
        self.assertEqual(report['witnessed_slots'],[1,2,3])
        self.assertEqual(report['by_surface']['main']['one'],1)
        with self.assertRaises(ValueError):
            card.summarize(jobs,flags)

    def test_motion_without_direct_touch(self):
        import impacts267
        report = impacts267.analyze()
        self.assertEqual(report['strict_tolerant'],{'00':11,'10':3,'11':336})
        self.assertEqual(report['missing_supported_goal_on_unwitnessed'],{'a':6,'b':5})
        out = report['bystander_beyond_limits']
        self.assertEqual([r['index'] for r in out],[100,102,106,108])
        self.assertTrue(all(not r['direct_robot_ticks'] and not r['other_run3'] and r['max_mm']>10 for r in out))
        self.assertEqual([r['strict'] for r in out],[True,True,False,True])

    def test_readers(self):
        doc = card.check()
        other = ind.verify(doc['controls']==350)
        self.assertEqual(doc['verdicts'],other['verdicts'])
        self.assertEqual(doc['receipts'],other['receipts'])
        self.assertEqual(doc['new_policy_trials'],0)


if __name__=='__main__':
    unittest.main()
