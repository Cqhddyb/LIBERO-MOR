from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_handback_frames as c


class DoubleRead(unittest.TestCase):
    def setUp(self):
        self.t = dict(source=dict(receipt='1'*64),token='2'*64)
        self.v = [dict(tick=k,capture=c.sample_key(self.t,k),rgb=['3'*64,'4'*64],repeat=['3'*64,'4'*64],
                       before='5'*64,after_first='5'*64,after_second='5'*64) for k in c.TICKS]
        self.r = dict(ticket=self.t,states='6'*64,replay='1'*64,views=self.v,engine='mesa-llvmpipe')

    def test_valid(self):
        self.assertTrue(c.verify(self.t,self.r,'6'*64))
        with self.assertRaises(ValueError):
            c.verify(self.t,self.r,'7'*64)

    def test_swapped_view(self):
        self.v[1]['repeat'].reverse()
        with self.assertRaises(ValueError):
            c.verify(self.t,self.r,'6'*64)

    def test_late(self):
        self.v[0]['tick'] += 1
        with self.assertRaises(ValueError):
            c.verify(self.t,self.r,'6'*64)

    def test_changed_state(self):
        self.v[1]['after_first']='7'*64
        with self.assertRaises(ValueError):
            c.verify(self.t,self.r,'6'*64)
