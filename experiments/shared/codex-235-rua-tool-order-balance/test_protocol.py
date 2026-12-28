from itertools import permutations
import unittest

import exam235 as e


class Tests(unittest.TestCase):
    def test_positions(self):
        orders = e.api.ORDERS
        self.assertEqual(set(orders),set(permutations(e.api.WORDS)))
        for i,(x,y,z) in enumerate(orders[:3]):
            self.assertEqual(orders[i+3],(x,z,y))

    def test_complete_split(self):
        plan,qs,pins = e.frozen()
        self.assertEqual([len(plan[k]) for k in e.PARTS],[9,168])
        self.assertEqual(set(plan['pilot']+plan['rest']),set(qs))
        self.assertEqual(len(set(pins.values())),177)
        self.assertEqual(len(e.api.grid(e.exam.examples())[0]),354)
        self.assertNotEqual(plan['workers']['2b']['model'],plan['workers']['8b']['model'])
        with self.assertRaises(ValueError):
            e.schedule(e.exam.packet_pins())
        with self.assertRaises(ValueError):
            e.verify('2b','pilot',{})

    def test_admission(self):
        host = e.api.api
        pair = dict(positive=[host.digest(bytes([v])*host.SIZE) for v in (1,2)],
                    negative=[host.digest(bytes([v])*host.SIZE) for v in (3,4)], instruction='move the cup')
        qs, cells = e.api.grid([pair])
        img = {host.digest(host.GRAY):host.GRAY}
        cell = cells[0]
        for i in range(6):
            key = cell['gray',i]
            raw = host.payload(qs[key],img)[:-1]
            if i<3:
                with self.assertRaises(ValueError):
                    e.endpoint.unpack(raw)
            else:
                self.assertEqual(e.endpoint.unpack(raw)[:3],(2,key,qs[key]['text']))
        for worker in e.endpoint.WORKERS.values():
            self.assertEqual(e.endpoint.unpack(worker.synthetic())[0],0)
        with self.assertRaises(ValueError):
            e.api.grid([pair,pair])
