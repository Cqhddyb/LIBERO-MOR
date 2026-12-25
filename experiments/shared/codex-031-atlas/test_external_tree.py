from copy import deepcopy
import tempfile
from pathlib import Path
import unittest

from bank_audit import sha,encode
import vla_diag_atlas_rua_tree as tree


class Interface(unittest.TestCase):
    def test_invalid_and_replay(self):
        def bad(packet):return dict(answer='not an option',output_tokens=3)
        policy=sha(b'fixture-only')
        study,_=tree.practice(policy,tree.Ledger(call=bad,fixture=True))
        pin=sha(encode(study)+b'\n')
        self.assertEqual(study['usage']['calls'],8)
        self.assertEqual(study['charged_ticks'],0)
        with self.assertRaises(ValueError):tree.restore(study,pin,'b'*64,True)
        with self.assertRaises(ValueError):tree.restore(study,'0'*64,policy,True)
        with self.assertRaises(ValueError):tree.verify(study)
        doc=tree.examine(policy,tree.Ledger(call=bad,fixture=True),study,pin)
        self.assertEqual(doc['usage']['calls'],48)
        self.assertTrue(all(r['declaration']=='NONE' and not r['correct'] for r in doc['rows']))
        tree.verify(doc,study,pin,fixture=True)
        for what in ('extra','missing','score','read'):
            altered=deepcopy(doc)
            if what=='extra':altered['calls'].append(doc['calls'][0])
            if what=='missing':altered['calls'].pop()
            if what=='score':altered['rows'][0]['correct']=True
            if what=='read':altered['rows'][1]['reads']=[]
            with self.assertRaises(ValueError):tree.verify(altered,study,pin,fixture=True)

    def test_uncertified_images_or_tokens(self):
        import numpy as np
        ref=tree.pg.pins()[0]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/ref['control']).mkdir()
            np.save(root/ref['control']/'before.npy',np.zeros((2,256,256,3),np.uint8))
            with self.assertRaises(ValueError):tree.Ledger(views=root,call=self.fail).request(1,'text',ref)
        for msg in [dict(answer='PLATE',output_tokens=0),dict(answer='PLATE',output_tokens=13),
                    dict(answer='DONE',output_tokens=True),dict(answer='PLATE',output_tokens=1,score=True)]:
            with self.assertRaises(ValueError):tree.Ledger(call=lambda _:msg,fixture=True).request(1,'text',ref)

    def test_constant_policy(self):
        self.assertFalse(tree.self_test()['policy_scores_published'])


if __name__=='__main__':unittest.main()
