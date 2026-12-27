import unittest

import routes175 as r


class Routes(unittest.TestCase):
    def test_partial_merge(self):
        p = dict(plane=.8,orientation=[1.,0.,0.,0.],found=dict(chocolate_pudding=[0.,0.],plate=[.1,.2]),
                 missing=dict(cream_cheese='blue_box',wooden_tray='wooden_tray'))
        q = r.merge(p,dict(cream_cheese=[0.,.1]))
        self.assertEqual(q['missing'],dict(wooden_tray='wooden_tray'))
        self.assertNotIn('cream_cheese',p['found'])
        self.assertEqual(r.merge(p,dict(missing='blue_box')),p)
        for extra in (None,dict(wooden_tray=[0.,.2]),dict(cream_cheese=[2.,.5])):
            with self.assertRaises(ValueError):
                r.merge(p,extra)
        with self.assertRaises(ValueError):
            r.merge(q,dict(cream_cheese=[0.,0.]))

    def test_keys(self):
        doc = r.locked()
        self.assertEqual(len(doc['rows']),40)
        self.assertEqual(sum(x['split']=='dev' for x in doc['rows']),8)
        self.assertEqual(sum(x['added'] is not None for x in doc['rows']),20)
        self.assertEqual(r.verify('dev',r.read(r.HERE/'dev_vision.json',r.DEV))['available'],4)
