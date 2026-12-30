"""Split and packaging tests. No physical calls or fabricated full-camera result."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_atlas_sorting_kit as k


class SortingKit(unittest.TestCase):
    def test_overlapping_rejections(self):
        state = k.partition(5,[1,2,3,4],[2,4],[1,4])
        self.assertEqual(state,['reset_excluded','camera_only_failed','motion_only_failed','both_failed','admitted'])
        self.assertEqual(k.select(state,'pilot'),[])
        self.assertEqual(k.select(state,'remaining'),[4])

    def test_no_backfill(self):
        for drop in range(6):
            eligible = [i for i in range(6) if i!=drop]
            state = k.partition(6,list(range(6)),eligible,eligible)
            pilot,remaining,full = [k.select(state,p) for p in k.PARTS]
            self.assertEqual(full,eligible)
            self.assertEqual(full,pilot+remaining)
            self.assertTrue(all(i<4 for i in pilot))
            self.assertFalse(set(pilot)&set(remaining))

    def test_bad_sources(self):
        for bad in ([2,1],[1,1],[True],[None],[-1],[3],['1'],[0]):
            with self.assertRaises(ValueError):
                k.partition(3,[1,2],bad,[])
            with self.assertRaises(ValueError):
                k.partition(3,[1,2],[],bad)

    def test_immutable_export(self):
        files = {'index.json':b'{}\n','003-0/episode.bddl':b'(x)'}
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d)/'kit'
            k.write_new(dest,files)
            with self.assertRaises(FileExistsError):
                k.write_new(dest,files)
            for altered in (dict(files,extra=b''), {'index.json':files['index.json']},dict(files,**{'index.json':b'{}'})):
                with self.assertRaises(ValueError):
                    k.check_folder(dest,altered)

    def test_real_pilot_binding(self):
        first = k.optics.read('egl_pilot.json',k.PILOT)
        self.assertEqual(k.optics.recount(first,True)['eligible'],1)
        plan = k.optics.read('plan.json',k.motion.PARENT)
        jobs = k.motion.load(k.WITNESS/'plan.json.gz',k.motion.ROSTER)['jobs']
        k.motion.bind(jobs,plan,k.optics.read('cpu.json.gz',k.motion.CPU))
        self.assertIn(0,k.motion.verify(False)['summary']['witnessed_slots'])
        roster = {}
        for i,goal in enumerate(plan['goals']):
            row = jobs[i]
            task,source = k.tables.SCENES[row['scene']].compile(0,goal)
            self.assertEqual(k.sha(source.encode()),row['bddl'])
            self.assertEqual(row['request'],task['request_id'])
            self.assertEqual(row['end'],first['rows'][0]['branches'][i]['end'])
            roster[row['request']] = dict(task=task)
        identity = dict(policy='1'*40,adapter='2'*64,reset_seed=0)
        result = k.entry.preview(roster,identity,[])
        self.assertFalse(result['authorized'])
        self.assertEqual(len(set(result['keys'].values())),2)
        with self.assertRaises(ValueError):
            k.entry.preview(roster,identity,[next(iter(result['keys'].values()))])

    def test_release(self):
        saved = json.loads((HERE/'release.json').read_bytes())
        self.assertEqual(k.pin(saved),'6a870fb241d33f09bed2bb5c92a2678842eb83dd5b9300bde2b3b5ac47178327')
        rows = {}
        for part,n in zip(k.PARTS,(8,320,328),strict=True):
            card,files,roster = k.build(saved['summary']['inputs']['cameras'],part)
            self.assertEqual(card,saved['summary'])
            self.assertEqual(k.sha(files['index.json']),saved['index_sha256'][part])
            self.assertEqual((len(roster),len(files)),(n,2*n+2))
            self.assertFalse(card['authorized'])
            self.assertIsNone(card['policy_score'])
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)/'out'
                k.write_new(root,files)
                k.check_folder(root,files)
            rows[part] = roster
        self.assertEqual(list(rows['full']),list(rows['pilot'])+list(rows['remaining']))
        self.assertEqual(rows['full'],{**rows['pilot'],**rows['remaining']})
        good = set(k.optics.read('cpu.json.gz',k.motion.CPU)['passed'])
        good.intersection_update(k.optics.read('egl.json.gz',card['inputs']['cameras'])['passed'])
        good.intersection_update(k.motion.verify(True)['summary']['witnessed_slots'])
        ledger = json.loads(files['screening.json'])
        self.assertEqual([x['slot'] for x in ledger if x['status']=='admitted'],sorted(good))
        self.assertEqual([r['slot'] for r in rows['full'].values()],[i for i in sorted(good) for _ in range(2)])
        identity = dict(policy='1'*40,adapter='2'*64,reset_seed=0)
        old = k.entry.index_keys(k.entry.inventory('full'),identity)
        keys = k.entry.preview(rows['full'],identity,list(old.values()))['keys']
        self.assertEqual(len(set(keys.values())),328)
        with self.assertRaises(ValueError):
            k.entry.preview(rows['pilot'],identity,list(keys.values()))

    def test_frozen_compiler(self):
        plan = k.optics.read('plan.json',k.motion.PARENT)
        records = set()
        for row in plan['jobs']:
            for goal,receipt in zip(plan['goals'],row['tasks'],strict=True):
                task,bddl = k.tables.SCENES[row['scene']].compile(0,goal)
                self.assertEqual(task['seed'],row['seed'])
                self.assertEqual(task['start_id'],row['start_id'])
                self.assertEqual(k.sha(bddl.encode()),receipt['bddl_sha256'])
                self.assertEqual(receipt,{n:task[n] for n in receipt})
                records.add(task['request_id'])
        self.assertEqual(len(records),360)


if __name__=='__main__':
    unittest.main()
