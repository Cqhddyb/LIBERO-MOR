"""Only tiny synthetic images. No issued inputs or simulation."""
import io
import json
from pathlib import Path
import subprocess as sp
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit501 as f
from fit501 import learner as r


class Routing(unittest.TestCase):
    rows = [['a','b',1],['a','b',-1]]

    def test_noun(self):
        self.assertEqual(r.requested(r.PREFIX+'soft cheese'+r.SUFFIX),'soft cheese')
        for name in ('', 'a ', 'a\nb','a1','*','a  b', 'Cup', 'a'*81):
            with self.assertRaises(ValueError):
                r.requested(r.PREFIX+name+r.SUFFIX)
        with self.assertRaises(ValueError):
            r.requested(r.PREFIX+'a'+r.SUFFIX+' extra')

    def test_validate(self):
        for rows in ([],self.rows[:1],[self.rows[0]]*2,[['a','a',1],['a','a',-1]],
                     [['a','b',True],self.rows[1]],[[1,None,1],self.rows[1]],self.rows[:1]+[['a',None,-1]]):
            with self.assertRaises(ValueError):
                r.groups(rows)

    def test_direction(self):
        mat = [[81,9],[9,1]]
        self.assertEqual(f.score(self.rows,mat,[81,9],'a'),dict(margin=64,side=1))
        self.assertEqual(f.score(self.rows,mat,[81,9],'b'),dict(margin=-64,side=-1))
        self.assertEqual(f.score(self.rows,mat,[45,5],'a'),dict(margin=0,side=-1))
        self.assertEqual(f.score(self.rows,mat,[81,9],'d'),f.score(self.rows,mat,[81,9],'unseen'))

    def test_syntax(self):
        for i in range(16):
            for j in (0,2):
                task = f.task.generate(i,j)[0]
                self.assertEqual(r.requested(task['instruction']), f.task.atlas.label(task['items'][j//2]))

    def test_range(self):
        for vec in ([0]*31, [-1]*32,[True]*32, [r.SIZE*255**2+1]*32):
            with self.assertRaises(ValueError):
                f.gram_row(vec)

    def test_worker(self):
        # Synthetic, with large integer dot products and a deliberately uninformative midpoint.
        frames = [bytes([v])*r.SIZE for v in (255,1)]
        b = r.fit(self.rows,frames)
        u = r.fit([[a,None,z] for a,_,z in self.rows],frames)
        mb,mu = r.load(io.BytesIO(b)),r.load(io.BytesIO(u))
        text = r.PREFIX+'b'+r.SUFFIX
        self.assertEqual(r.predict(mb,text,frames[0]),dict(side=-1,margin=-254**2*r.SIZE))
        self.assertEqual(r.predict(mu,text,frames[0]),dict(side=1,margin=254**2*r.SIZE))
        self.assertEqual(r.predict(mb,text,bytes([128])*r.SIZE),dict(side=-1,margin=0))
        with self.assertRaises(ValueError):
            r.load(io.BytesIO(b[:-1]))
        with self.assertRaises(ValueError):
            r.predict(mu,text,b'')
        with TemporaryDirectory() as cwd:
            sample = sp.run(f.command('fit'),cwd=cwd,env=f.subenv(),input=r.encode(self.rows)+b''.join(frames),
                            stdout=sp.PIPE,check=True,timeout=20).stdout
            self.assertEqual(sample,b)
            out = sp.run(f.command('route'),cwd=cwd,env=f.subenv(),input=b+text.encode()+b'\n'+frames[0],
                         stdout=sp.PIPE,check=True,timeout=20).stdout
            self.assertEqual(out,b'ready\n'+r.encode(r.predict(mb,text,frames[0])))


if __name__=='__main__':
    unittest.main()
