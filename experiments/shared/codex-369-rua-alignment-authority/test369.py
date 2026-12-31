import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run369 as host
import read369 as a
from fit369 import policy


class TestAuthority(unittest.TestCase):
    def test_roles_never_exposed_in_packet(self):
        black = bytes(policy.SIZE)
        for i in a.TEST:
            for j in (0,1):
                text = a.task.generate(i,j)[0]['instruction']
                data = policy.packet(text,black)
                self.assertEqual(policy.parse(data),(a.label(i,j)//4,text,black))
                self.assertEqual(data,text.encode()+b'\n'+black)
                self.assertEqual(a.label(i,j)%4,3-a.label(i,1-j)%4)

    def test_splits(self):
        self.assertEqual((len(a.TRAIN),len(a.TEST),len(set(a.TRAIN+a.TEST))),(47,23,70))
        self.assertEqual(sum(a.fit()['support']),94)
        self.assertEqual(sum(a.fit()['main_support']),46)
        self.assertEqual(len(set(a.fit()['heads'])),16)
        self.assertTrue(a.valid(a.lock()))
        for phase,ids in a.PHASES.items():
            self.assertEqual(len(a.plan()['phases'][phase]),len(ids)*4)
        self.assertEqual(len(a.mixtures()),48)
        for i in (0,10,46,48,72):
            with self.assertRaises(ValueError):
                a.key(i,0,'direct')

    def test_threshold_and_proprio(self):
        for height,tick,expected in ((99999,230,255),(100000,230,230),(100001,220,223)):
            z = [800000]*tick+[800000+height]*(280-tick)
            for side,margin,expected_len in [('direct',0.,0),('hybrid',2.,0),('hybrid',1.99,expected)]:
                active = False
                history = []
                for t in range(280):
                    active = host.decision({'margin':margin},side,active,z[:t+1])
                    history.append(active)
                self.assertEqual(history,[t<expected_len for t in range(280)])
                self.assertEqual(a.authority(side,margin,z)[0],expected_len)

    def test_no_second_delegation(self):
        self.assertFalse(host.decision({'margin':0.1},'hybrid',False,[0]*240))
        self.assertEqual(a.authority('hybrid',0.,[0]*280),(255,'cap'))
        self.assertRaises(ValueError,a.authority,'direct',1.,[0]*279)

    def test_choice(self):
        self.assertEqual(policy.choice([2.,1.,2.,0.]),(0,0.))
        self.assertRaises(ValueError,policy.choice,[1.,2.,3.,float('nan')])
        self.assertRaises(ValueError,policy.choice,[0.]*3)

    def test_synthetic_response(self):
        text = 'slide only the butter without lifting it test'
        data = policy.packet(text,bytes(policy.SIZE))
        row = policy.reply(data,[1.,0.,2.,0.],bytes(16*policy.SPAN),222)
        row.pop('plan')
        row['commands'] = a.fit()['heads'][2]
        a.receipt(row,text,False)
        for field,value in [('margin',0.),('compute_ns',0),('head',1),('commands',a.fit()['heads'][0])]:
            self.assertRaises(ValueError,a.receipt,dict(row,**{field:value}),text,False)

    @unittest.skipUnless((a.HERE/'pilot.json.gz').is_file(),'no registered pilot yet')
    def test_real_receipt_tampering(self):
        rows = a.verify('pilot')
        for field,value in [('reads',2),('owner','S'*280),('clock',[5,1,1,1,2]),('front','0'*64),
                            ('replay','e'*64),('key',rows[1]['key'])]:
            self.assertRaises(ValueError,a.recount,dict(rows[0],**{field:value}),24,0,'direct')
        x = copy.deepcopy(rows[0])
        x['motion']['commands']='5'*64
        x['replay']=a.pin(x['motion'])
        self.assertRaises(ValueError,a.recount,x,24,0,'direct')
        self.assertRaises(ValueError,a.summary,rows[::-1],a.PHASES['pilot'])


if __name__=='__main__':
    unittest.main()
