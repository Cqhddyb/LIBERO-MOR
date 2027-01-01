import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import suffix426 as s


class Breakpoint(unittest.TestCase):
    def test_no_reissue(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in s.BASE:
                (folder/name).touch()
            s.check_files(folder,s.BASE)
            for name in ('replay.spent','verified.json','ambiguous'):
                (folder/name).touch()
                with self.assertRaises(ValueError):
                    s.check_files(folder,s.BASE)
                (folder/name).unlink()

    def test_partition(self):
        jobs = [dict(key=str(i)) for i in range(48)]
        plan = dict(phases=dict(rest=jobs))
        units = [dict(motion=j) for j in jobs[:34]]
        def check(rows):
            return s.commitment(plan,rows,units[-1])
        proof = check(units[:-1])
        self.assertEqual(proof['replay_only']['key'],'33')
        self.assertEqual(proof['unissued'],list(map(str,range(34,48))))
        for bad in (units,units[:-2],units[1:],units[:-1][::-1]):
            with self.assertRaises(ValueError):
                check(bad)
        jobs[-1] = jobs[0]
        with self.assertRaises(ValueError):
            check(units[:-1])


if __name__=='__main__':
    unittest.main()
