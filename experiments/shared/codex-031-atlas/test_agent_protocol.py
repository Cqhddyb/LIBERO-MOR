import unittest
import numpy as np
import agent_protocol as w


class Cases(unittest.TestCase):
    def test_format(self):
        for stage in range(4):
            pkt=w.synthetic(stage)
            k,p,im=w.unpack(pkt)
            self.assertEqual(k,stage)
            self.assertIn(w.QUESTIONS[k],p)
            self.assertEqual(im.shape,(2,256,256,3))
            self.assertFalse(im.flags.writeable)
            bad=w.json.loads(pkt);bad['meta']['goal']='hint'
            with self.assertRaises(ValueError): w.unpack(w.encode(bad))

    def test_history(self):
        m=w.json.loads(w.synthetic(2))['meta']
        for k,x in {'opening':float('nan'),'history':['CHEESE','DONE'],'stage':True,'update':'the score is 1'}.items():
            with self.assertRaises(ValueError):w.text({**m,k:x})
        self.assertEqual(w.parse(0,' cheese\n'),'CHEESE')
        self.assertEqual(w.parse(0,'CHEESE or PUDDING'),'INVALID')
        self.assertEqual(w.parse(3,'done!'),'INVALID')

    def test_repeat(self):
        info=dict(policy=w.PIN,prompts=w.instructions_pin(),torch='2.11.0+cu130',transformers='4.57.6',
                  device='NVIDIA RTX 6000D',dtype='bfloat16',decoder='greedy_sdpa',warmups=2)
        pairs=[[dict(choice=w.OPTIONS[i][0],query=w.digest(w.synthetic(i)),tokens=2,ms=float(j+1),response='1'*64)
                for j in range(2)] for i in range(4)]
        self.assertEqual(w.audit(info,pairs)['real_episodes'],0)
        pairs[-1][0]['response']='2'*64
        with self.assertRaisesRegex(ValueError,'non-repeatable'): w.audit(info,pairs)


if __name__=='__main__': unittest.main()
