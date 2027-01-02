from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import check488 as audit
from check488 import j
import adapter488


class Judge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit, cls.index = j.build()
        cls.lookup = audit.verify_kit(cls.kit,cls.index)
        cls.actor = j.digest((HERE/'adapter488.py').read_bytes().replace(b'\r\n',b'\n'))
        cls.good = dict(schema=j.REPLIES,kit_sha256=audit.KIT,judge_sha256=cls.actor,
                        answers=[dict(id=q['id'],strict=adapter488.adjudicate(q)) for q in cls.kit['questions']])
        cls.example = j.example()

    def test_set_audit(self):
        self.assertEqual(j.stamp(self.example),audit.CARD)
        self.assertEqual(j.read(HERE/'example.json'),self.example)
        audit.verify_counts(self.example,self.lookup,self.index)
        self.assertTrue(self.example['judges']['reference']['matches_fixtures'])
        self.assertEqual(sum(x['matches_fixtures'] for x in self.example['judges'].values()),1)
        self.assertFalse(self.example['certified'])
        self.assertEqual(self.example['policy_trials'],0)

    def test_equal_total_wrong_goal(self):
        rows = self.example['judges']
        old = rows['original_goal']['holds']
        self.assertEqual(old['accepted'],rows['reference']['holds']['accepted'])
        self.assertEqual((old['false_accept'],old['false_reject'],old['missed_contrasts']), (40,40,80))
        self.assertEqual(old['by_condition']['a']['correct'],200)

    def test_timing(self):
        last = self.example['judges']['last_frame']
        self.assertEqual(last['holds']['correct'],400)
        self.assertEqual(last['boundary']['correct'],80)
        self.assertEqual(last['boundary']['by_condition'][j.BOUNDARIES[0]]['false_accept'],0)
        self.assertEqual(last['boundary']['by_condition'][j.BOUNDARIES[1]]['false_accept'],80)

    def test_writer_and_completion_independent(self):
        for name,axes in [('requires_done',(0,40)), ('direct_only',(40,0))]:
            x = self.example['judges'][name]['holds']
            self.assertEqual((x['writer_flips'],x['report_flips']), axes)
            self.assertEqual(x['all_four_correct'],80)

    def test_order_independent_and_reversed_goal(self):
        doc = deepcopy(self.good)
        doc['answers'].reverse()
        self.assertTrue(j.score(doc,self.actor,j.stamp(doc))['judges']['submitted']['matches_fixtures'])
        for r in doc['answers']:
            r['strict'] = not r['strict']
        result = j.score(doc,self.actor,j.stamp(doc))
        self.assertEqual(result['judges']['submitted']['holds']['reversed_contrasts'],80)
        audit.verify_counts(result,self.lookup,self.index,{r['id']:r['strict'] for r in doc['answers']})

    def test_nontrivial_judge_crosscheck(self):
        pred = {k:int(k[-1],16)<6 for k in self.lookup}
        fake = deepcopy(self.good)
        for r in fake['answers']:
            r['strict'] = pred[r['id']]
        result = j.score(fake,self.actor,j.stamp(fake))
        audit.verify_counts(result,self.lookup,self.index,pred)

    def test_bad_ledgers(self):
        other = '1'*64
        for actor,seal in [(self.actor,other),(other,j.stamp(self.good))]:
            with self.assertRaises(ValueError):
                j.score(self.good,actor,seal)
        for edit in (lambda d:d.update(unknown=1),lambda d:d.update(kit_sha256=other),
                     lambda d:d.update(schema='another'),lambda d:d['answers'].pop(),
                     lambda d:d['answers'][0].update(id=other), lambda d:d['answers'][0].update(strict=1),
                     lambda d:d['answers'][0].update(extra=1),lambda d:d['answers'][0].update(d['answers'][1])):
            fake = deepcopy(self.good)
            edit(fake)
            with self.assertRaises(ValueError):
                j.score(fake,self.actor,j.stamp(fake))

    def test_export_and_standalone_adapter(self):
        with TemporaryDirectory() as d:
            path,out = Path(d)/'kit.json',Path(d)/'answers.json'
            self.assertEqual(j.export(path)['kit_sha256'],audit.KIT)
            with self.assertRaises(FileExistsError):
                j.export(path)
            cmd = [sys.executable,'-B','-I','-S',str(HERE/'adapter488.py'),str(path),str(out),'--pin']
            bad = subprocess.run(cmd+['f'*64],capture_output=True)
            self.assertNotEqual(bad.returncode,0)
            self.assertFalse(out.exists())
            ok = subprocess.run(cmd+[audit.KIT],check=True,capture_output=True,text=True)
            self.assertEqual(j.read(out),self.good)
            self.assertEqual(ok.stdout.strip(),f'--actor {self.actor} --seal {j.stamp(self.good)}')
            self.assertNotEqual(subprocess.run(cmd+[audit.KIT],capture_output=True).returncode,0)
            self.assertEqual(j.read(out),self.good)
            dup = Path(d)/'dup.json'
            dup.write_bytes(b'{"judge":1,"judge":1}')
            with self.assertRaises(ValueError):
                j.read(dup)
