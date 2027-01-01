"""Only artificial, disjoint sensory identifiers. No model calls, I/O or simulations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import views444 as x
from views444 import a,cross


def synthetic():
    calls,rows = {},[]
    for i in a.INDEX:
        for j in range(4):
            for s in 'HL':
                images = [a.digest([i,j,'start']),a.digest([i,j,'front',s]),a.digest([i,j,'wrist',s])]
                answer = a.ask_high(i,j)==(s=='H')
                header = a.sha(a.peer.wire.header(a.prompt(i,j),images))
                calls[i,j,s] = dict(images=images,turn=dict(value=answer,header=header))
                rows.append(dict(start=i,role=j,end=150 if s=='H' else 210,images=images,answer=answer,
                                 live=dict(hold=s=='H',strict=True), inverse=dict(hold=s=='L',strict=False)))
    return dict(rows=rows), calls


class Compile(unittest.TestCase):
    def test_crossing(self):
        raw, calls = synthetic()
        panel,old,jobs = x.compile_cases(raw,calls)
        self.assertEqual((len(old),len(jobs)),(32,96))
        self.assertEqual(set(old)|{j['header'] for j in jobs},cross.validate(panel))
        index = {j['header']:j for j in jobs}
        self.assertEqual(list(index),sorted(index))
        answers = dict(old)
        for row in panel['rows']:
            i,j = row['start'],row['role']
            for code,h in row['keys'].items():
                if h in old:
                    self.assertEqual(code[0],code[1])
                    self.assertEqual(a.ask_high(i,j),code[2]=='H')
                    continue
                job = index[h]
                self.assertEqual(job['images'],[a.digest([i,j,'start']),a.digest([i,j,'front',code[0]]),
                                                a.digest([i,j,'wrist',code[1]])])
                self.assertEqual(x.HIGH in job['text'],code[2]=='H')
                self.assertEqual(x.LOW in job['text'],code[2]=='L')
                answers[h] = code[0]==code[2]
        self.assertEqual(cross.score(panel,answers)['exact_patterns'],dict(front=16))

    def test_binding(self):
        raw, calls = synthetic()
        calls[7,1,'H']['images'][0]='0'*64
        with self.assertRaises(ValueError):
            x.compile_cases(raw,calls)
        raw, calls = synthetic()
        calls[15,3,'L']['turn']['value']=not calls[15,3,'L']['turn']['value']
        with self.assertRaises(ValueError):
            x.compile_cases(raw,calls)
        with self.assertRaises(ValueError):
            x.combine([1,2,3],[2,1,4],'HHL')

    def test_packet(self):
        frames = {}
        for j in range(3):
            rgb = bytes([j])*a.SIZE
            x.bind(frames,a.sha(rgb),rgb)
        job = dict(images=list(frames),text='synthetic')
        b = x.packet(job,frames)
        self.assertEqual(b,a.peer.wire.header('synthetic',list(frames))+b''.join(frames.values()))
        frames[job['images'][0]]=rgb
        with self.assertRaises(ValueError):
            x.packet(job,frames)


if __name__ == '__main__':
    unittest.main()
