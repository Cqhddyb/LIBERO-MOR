from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import frontier452 as f


class Frontier(unittest.TestCase):
    def test_split(self):
        plan = f.read(f.HERE/'plan.json')
        keys = [m['key'] for m in plan['registration']]
        prefix = keys[:f.CUT]
        self.assertEqual(f.partition(plan,prefix,prefix,prefix),keys[f.CUT:])
        for bad in (prefix[1:],prefix+[prefix[0]],prefix+[keys[f.CUT]],prefix[1:]+keys[-1:],prefix[:-1]+[prefix[0]]):
            for pos in range(3):
                channels = [prefix]*3
                channels[pos] = bad
                self.assertRaises(ValueError,f.partition,plan,*channels)
        self.assertRaises(ValueError,f.partition,dict(plan,registration=plan['registration'][::-1]),prefix,prefix,prefix)


if __name__=='__main__':
    unittest.main()
