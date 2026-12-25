import unittest
import mask_feedback as m


class Mask(unittest.TestCase):
    def test_masked_inputs(self):
        new,old,_,_=m.schedule()
        for (src,_),j in zip(old,new,strict=True):
            self.assertEqual(j.note.sources,src.note.sources)
            for choice in (None,*m.TOOLS):
                self.assertEqual(j.prompt(choice),src.prompt(choice).replace('PASS.','----.').replace('FAIL.','----.'))
            self.assertNotEqual(j.pin,src.pin)
        with self.assertRaises(ValueError):m.mask(new[0])

    def test_matched_direction(self):
        a=[(0,'PLATE','DONE',True)]*16
        b=[(0,'BASKET','DONE',False)]*16
        self.assertEqual(m.changes(a,b)['lost'],16)
        self.assertEqual(m.changes(b,a)['gained'],16)
        with self.assertRaises(ValueError):m.changes(a,b[1:])


if __name__=='__main__':unittest.main()
