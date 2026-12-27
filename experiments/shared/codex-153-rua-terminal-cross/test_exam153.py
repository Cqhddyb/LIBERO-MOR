import unittest

import exam153 as ex
from exam153 import f,tree,sha,encode


class Terminal(unittest.TestCase):
    def test_grid(self):
        spec = f.checked()
        self.assertEqual(sha(encode(spec)+b'\n'),ex.PIN)
        self.assertEqual(len(spec['rows']),80)
        self.assertEqual(sum(sum(row['truth'].values()) for row in spec['rows']),60)
        self.assertEqual(len(spec['inputs']),324)
        self.assertEqual(len(set(spec['pilot']+spec['rest'])),324)
        for model in f.MODELS:
            self.assertEqual(len(ex.group(model,'pilot')),8)
            self.assertEqual(len(ex.group(model,'rest')),316)
        for row in spec['rows']:
            self.assertEqual(set(row['questions']),set(f.GOALS))
            for k in row['questions'].values():
                self.assertEqual(k in spec['pilot'],row is spec['rows'][0])

    def test_no_history(self):
        spec = f.checked()
        for g,k in spec['gray'].items():
            raw = f.packet(spec,k,{})
            stage,key,text,views = ex.e.model.unpack(raw[:-1])
            self.assertEqual((stage,key,text),(3,k,f.prompt(g)))
            self.assertTrue((views==127).all())
            self.assertNotIn('RETRY',text)
            self.assertNotIn('History',text)
            self.assertNotIn('opening',text)
            self.assertNotIn('blocked',text)
        image = spec['pilot'][4]
        pixel = tree.pixel_id(spec['inputs'][image]['rgb'])
        self.assertRaises(ValueError,f.packet,spec,image,{pixel:f.GRAY*2})

    def test_incomplete(self):
        for model in f.MODELS:
            self.assertRaises(ValueError,ex.verify,model,'pilot',dict(model=model,part='pilot',roster=ex.PIN,
                                                                      calls=[],receipts=[],gate={}))
        self.assertRaises(ValueError,ex.group,'fake','rest')
        self.assertRaises(ValueError,ex.group,'2b','subset')


if __name__=='__main__':
    unittest.main()
