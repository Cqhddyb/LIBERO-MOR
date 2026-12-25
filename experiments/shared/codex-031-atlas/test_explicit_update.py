import unittest
import explicit_update as x


class Language(unittest.TestCase):
    def test_structural_control(self):
        cases,old,jobs,views=x.schedule()
        self.assertEqual(len(old),16)
        for c in cases:
            a,b=[x.prompt(c,arm) for arm in x.ARMS[1:]]
            prefix,_,tail=a.partition('User update: ')
            self.assertTrue(b.startswith(prefix))
            t=[m.partition('Use this current instruction: Put ')[2].split('.\n')[0].split(' and ') for m in (a,b)]
            self.assertEqual(t[0],t[1][::-1])
            self.assertIn(x.bank.ORDER[c.swap^c.order],tail)
            self.assertNotIn(x.bank.UPDATE[c.swap],tail)
            self.assertEqual(x.prompt(c,'relative'),x.exam.prompt(c))
            self.assertEqual(a.splitlines()[-1],x.exam.ASK)

    def test_gain_loss_and_invalid(self):
        yes=('PLATE','DONE',True)
        no=('BASKET','DONE',False)
        invalid=('INVALID','NONE',False)
        result=x.compare(dict(relative=[yes,no]*8,pudding_first=[yes,yes]*8,cheese_first=[invalid,no]*8))
        self.assertEqual(result['arms']['pudding_first']['vs_relative']['gain'],8)
        self.assertEqual(result['arms']['cheese_first']['vs_relative']['loss'],8)
        self.assertEqual(result['arms']['cheese_first']['all']['false_done'],8)
        self.assertEqual(result['arms']['cheese_first']['all']['no_declaration'],8)
        self.assertEqual(result['same_valid_route'],0)


if __name__=='__main__':unittest.main()
