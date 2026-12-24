from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import route_worker
from route_split import check_roles


class Hardware(unittest.TestCase):
    def test_distinct_roles(self):
        good = '# gpu  pid type\n0 100 G\n0 200 C\n1 300 C\n2 800 C\n3 - -'
        check_roles(good,0,1,100,200,300)
        for bad in (good+'\n1 400 C', good+'\n3 200 C', good.replace('1 300','0 300'),
                    good.replace('100 G','100 C'), good.replace('1 300','1 301')):
            with self.assertRaises(ValueError):
                check_roles(bad,0,1,100,200,300)
        with self.assertRaises(ValueError):
            check_roles(good,0,0,100,200,300)

    def test_pin(self):
        files = route_worker.pin()['files']
        self.assertEqual(len(files),14)
        self.assertEqual(sum(n for n,_ in files.values()),17545907231)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                route_worker.verify_8b(tmp)
            for f in files:
                (Path(tmp)/f).touch()
            with self.assertRaises(ValueError):
                route_worker.verify_8b(tmp)
