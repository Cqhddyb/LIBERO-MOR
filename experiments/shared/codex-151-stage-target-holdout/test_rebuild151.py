from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import rebuild151 as r


class Materials(unittest.TestCase):
    def test_grid(self):
        chunks = [r.allocation(i) for i in range(-1,3)]
        self.assertEqual([len(c) for c in chunks],[2,38,40,40])
        self.assertEqual(sum(chunks,()),r.KEYS)
        self.assertEqual(len(set(r.KEYS)),120)
        self.assertEqual(Counter(r.corpus.target_id(k) for k in r.KEYS),{0:40,1:40,2:40})
        self.assertTrue(all(20<=k[1]<40 for k in r.KEYS))
        self.assertRaises(ValueError,r.allocation,True)
        self.assertRaises(ValueError,r.allocation,3)

    def test_recovery_identity(self):
        self.assertEqual(r.digest(r.roster(-1)),'af088298e12a4ebd2dcd3394553a50bed8a347023e400faaffe778fcd8ba49f5')
        for lane in range(-1,3):
            plan = r.roster(lane)
            for a,b in zip(plan['items'][::2],plan['items'][1::2],strict=True):
                self.assertEqual(a['first_rgb'],b['first_rgb'])
                self.assertEqual(a['pixels'],b['pixels'])
                self.assertTrue(min(a['pixels'][0])>0)
            names = [x['old_record'] for x in plan['items']]
            self.assertRaises(ValueError,r.verify,dict(plan=plan,rendered=names,replayed=names[::-1]),lane)

    def test_block_repeat_and_missing_input(self):
        with TemporaryDirectory() as d:
            self.assertRaises(FileExistsError,r.execute,Path(d),-1,None)
            self.assertRaises(FileNotFoundError,r.execute,Path(d),1,None)
            self.assertRaises(ValueError,r.files,Path(d),r.KEYS[0])


if __name__=='__main__':
    unittest.main()
