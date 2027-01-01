"""Offline tests for a non-retryable partial pilot, without a simulator or policy."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pilot446 as f


class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = f.a.design()

    def test_spent_immutable(self):
        cap = f.checkpoint(self.data)
        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()
            spent = path/cap['key']
            spent.mkdir()
            f.save(spent/'issued.spent',cap['key'])
            (spent/'reset.spent').write_bytes(f.run.RESET)
            (spent/'input.bddl').write_bytes(f.a.task.generate(0,0)[1].encode())
            f.fresh(self.data,'molmo','pilot',path)
            (path/f.remaining(self.data[1],'molmo')[0]['key']).mkdir()
            with self.assertRaises(ValueError): f.fresh(self.data,'molmo','pilot',path)
            with self.assertRaises(ValueError): f.fresh(self.data,'tbd','rest',path)
            (spent/'extra').touch()
            with self.assertRaises(ValueError): f.original(self.data,path)

    def test_no_missing_imputation(self):
        self.assertIsNone(f.checkpoint(self.data)['outcome'])
        for model in f.a.MODELS:
            doc = dict(plan=f.PIN,model=model,phase='pilot',interrupted=f.checkpoint(self.data),units=[])
            with self.assertRaises(ValueError): f.assess(self.data,model,'pilot',doc)
            doc['interrupted']['outcome'] = False
            with self.assertRaises(ValueError): f.assess(self.data,model,'pilot',doc)

    def test_unchanged_keys(self):
        plan = self.data[1]
        original = [j['key'] for m in f.a.MODELS for j in f.a.rows(plan,m,'pilot')]
        remaining = [j['key'] for m in f.a.MODELS for j in f.remaining(plan,m)]
        self.assertEqual([f.FAILED,*remaining],original)
        self.assertEqual(len(set(original)),8)

if __name__ == '__main__': unittest.main()
