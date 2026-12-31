from io import BytesIO
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from enroll379 import wire as w, code, generation


class TestMessages(unittest.TestCase):
    def test_complete_json_only(self):
        self.assertEqual(w.decision(' {"tool": "redirect"}\n','tool'),'redirect')
        self.assertIs(w.decision('{"aligned":false}','aligned'),False)
        for s in ['{"tool":"keep","tool":"redirect"}','["tool","keep"]','{"tool":"keep","why":0}',
                  '```{"tool":"keep"}```','keep','{"tool":"keep"}{}','{"tool":["redirect"]}','null']:
            self.assertIsNone(w.decision(s,'tool'))
        for s in ['{"aligned":0}','{"aligned":"true"}','{"aligned":true,"aligned":true}']:
            self.assertIsNone(w.decision(s,'aligned'))

    def test_two_turns(self):
        images = [bytes([k])*w.SIZE for k in (10,13,9)]
        cue = w.route('slide only the butter',False)
        q = w.report('slide only the butter','keep')
        a,b = w.packet(cue,images[:2]),w.packet(q,images)
        stream = BytesIO(a+b)
        self.assertEqual(w.receive(stream),(a,cue,images[:2]))
        self.assertEqual(w.receive(stream),(b,q,images))
        self.assertIsNone(w.receive(stream))
        for raw in (a[:-1], a[:-2*w.SIZE]+images[1]+images[0],b.replace(b'{',b'{"id":0,',1)):
            with self.assertRaises(ValueError):
                w.receive(BytesIO(raw))

    def test_balance_and_bounds(self):
        for flip in (False,True):
            q = w.route('test',flip)
            self.assertEqual(q.index('"keep"')>q.index('"redirect"'),flip)
        row = dict(input_tokens='a'*64,length=300,generated=[4]*24,text='{"aligned":false}',
                   prompt=w.sha(b'q'),images=['b'*64]*3)
        self.assertIs(generation(row,'q',row['images'],'aligned'),False)
        row['generated'].append(1)
        with self.assertRaises(ValueError):
            generation(row,'q',row['images'],'aligned')
        self.assertEqual(len(set(code())),4)


if __name__=='__main__':
    unittest.main()
