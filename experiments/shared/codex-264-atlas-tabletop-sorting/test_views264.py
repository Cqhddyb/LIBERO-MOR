"""Camera reader negatives. All pictures and counts in this file are synthetic."""
from copy import deepcopy
import unittest

import views264 as v
import check_views264 as other


def mock(i=0):
    state = v.physical()['rows'][i]['branches'][0]['state']
    b = dict(trace=state['trace'],end=state['end'],passed=True,pixels=[86]*4+[0],samples=0,
             rgb={'agentview':'1'*64,'robot0_eye_in_hand':'2'*64})
    return dict(ticket=deepcopy(v.ticket(i)),branches=[b,deepcopy(b)])


class View(unittest.TestCase):
    def test_keep_rejections_and_require_full_coverage(self):
        for i in (54,62,69,75,80):
            self.assertRaises(ValueError,v.ticket,i)
        self.assertRaises(ValueError,v.ticket,True)
        self.assertRaises(ValueError,v.panel,[mock(1)],True,v.DEVICE)
        self.assertRaises(ValueError,v.panel,[mock()],False,v.DEVICE)
        self.assertRaises(ValueError,v.panel,[mock()],True,['unknown','driver'])
        p = v.panel([mock(i) for i in v.physical()['passed']],False,v.DEVICE)
        self.assertEqual((p['graphs'],p['requests'],p['policy_calls'],p['robot_witnesses']),(175,350,0,0))

    def test_second_reader_uses_pixel_area(self):
        rows = [mock(i) for i in v.physical()['passed']]
        rows[1]['branches'][1]['pixels'][0]=85
        full = v.panel(rows,False,v.DEVICE)
        card = other.recount(full,False)
        self.assertEqual((card['eligible'],card['minimum_pixels']),(174,86))
        self.assertEqual(card['rejected'],{'1':['image_mismatch','pixels']})
        full['by_room']['kitchen'] += 1
        self.assertRaises(ValueError,other.recount,full,False)

    def test_cannot_detach_camera_from_cpu(self):
        x = mock()
        x['ticket']['physical'] = v.ticket(1)['physical']
        self.assertRaises(ValueError,v.inspect,x)
        x = mock()
        x['ticket']['tasks'].reverse()
        self.assertRaises(ValueError,v.inspect,x)
        x = mock()
        x['branches'][1]['trace'] = mock(1)['branches'][1]['trace']
        self.assertEqual(v.inspect(x),['cpu_mismatch'])

    def test_neither_a_copy_nor_a_branch_leak(self):
        x = mock()
        self.assertFalse(v.inspect(x))
        x['branches'][0]['rgb']['agentview']='2'*64
        self.assertEqual(v.inspect(x),['camera_setup','image_mismatch'])
        x = mock()
        x['branches'][1]['samples']=1
        self.assertEqual(v.inspect(x),['camera_setup'])
        x = mock()
        x['branches'][1]['pixels'][3]=85
        self.assertEqual(v.inspect(x),['image_mismatch','pixels'])
        x['branches'][0]['pixels'][3]=85
        self.assertEqual(v.panel([x],True,v.DEVICE)['rejected'],{'0':['pixels']})


if __name__=='__main__':
    unittest.main()
