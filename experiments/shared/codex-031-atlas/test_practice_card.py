import unittest
from bank_audit import HERE
import vla_diag_atlas_practice_card as card


class Recount(unittest.TestCase):
    def test_reused_rows(self):
        result=card.build()
        self.assertEqual(result['usage']['exam_cells'],128)
        self.assertEqual(result['usage']['new']['calls'],result['reads'])
        self.assertEqual(result['usage']['practice']['calls'],6)
        self.assertEqual(result['arms']['same_order']['swap_to_plate'],0)
        self.assertEqual(result['mask_vs_labeled']['lost'],3)
        self.assertIn('3/16 routes',card.markdown(result))

    def test_collisions(self):
        with self.assertRaises(ValueError):card.ledger([{'key':'a'}]*128,[],[])
        sample=dict(reused=False,reply=dict(query='a',tokens=1))
        rows=[dict(key=str(i),route=sample,declaration=None) for i in range(128)]
        with self.assertRaises(ValueError):card.ledger(rows,[],[])


if __name__=='__main__':unittest.main()
