import unittest
import align154 as a


def row(i,truth,old,new):
    return dict(condition=i,status='paired',goal='ar',actual='ap',original_question=str(i),
                terminal_question=str(i//2),rgb=str(i//2),strict=truth,before=old,after=new)


class Limits(unittest.TestCase):
    def test_denominators(self):
        trials = [row(0,True,'FAILED','DONE'),row(1,True,'DONE','DONE'),row(2,False,'FAILED','INVALID'),
                  dict(condition=3,strict=None,status='truncated'),dict(condition=4,strict=True,status='late')]
        s = a.summarize(trials)
        self.assertEqual((s['registered'],s['question_pairs'],s['distinct_after']),(5,3,2))
        self.assertEqual((s['wrong_route'],s['known_unpaired_positive'],s['physical_unknown']),(3,1,1))
        self.assertEqual(s['positive']['corrected'],1)
        self.assertEqual(s['negative']['new_errors'],1)
        self.assertEqual(s['after']['invalid_negative'],1)
        self.assertRaises(ValueError,a.summarize,trials+trials[:1])

    def test_no_opportunity(self):
        s = a.summarize([dict(condition=0,strict=None,status='unconfirmed')])
        self.assertEqual(s['positive']['n'],0)
        self.assertIsNone(s['before']['correct_declaration']['rate'])
        self.assertIsNone(s['after']['correct_declaration']['rate'])

    def test_completed_motion_required(self):
        self.assertRaises(ValueError,a.attach,a.e.room.PLAN[0],['PUDDING','BASKET','RETRY'],[],[],False,'',{})


if __name__=='__main__':
    unittest.main()
