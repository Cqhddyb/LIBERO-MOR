"""Refuse answer, image, first-choice, tie and rotation shortcuts."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit296 as a
from audit296 import x,score,second,tools,pin


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.logs,cls.answers = x.matched('dev')
        cls.profile = pin('synthetic-constant-A')
        cls.receipt = dict(tools.adapter.binding(cls.plan,cls.profile), events=[
            dict(question=q['key'],answer='A',wait_ns=1) for q in cls.plan['requests']])

    def test_external_has_no_first_selection(self):
        d = a.external('dev',self.profile,self.receipt,pin(self.receipt))
        self.assertEqual(d['decision'],x.read(HERE/'controls.json')['dev']['constant_A'])
        self.assertFalse(d['initial_selection_available'])
        self.assertEqual(d['host_wait_ns'],96)
        self.assertNotIn('selected_forward',d['decision']['views']['fresh']['menus'][0])
        self.assertEqual(d['contrasts']['stability']['fresh']['identical_tool'],0)

    def test_unscheduled(self):
        for err in ('seal','participant','missing','repeat','time','malformed','phase'):
            d = deepcopy(self.receipt)
            if err=='missing':
                d['events'].pop()
            if err=='repeat':
                d['events'][0] = d['events'][1]
            if err=='time':
                d['events'][0]['wait_ns'] = True
            if err=='malformed':
                d['events'][0]['answer'] = 'AB'
            if err=='phase':
                d['part'] = 'transfer'
            self.assertRaises(ValueError,a.external,'dev',pin('other') if err=='participant' else self.profile,
                              d,pin('changed') if err=='seal' else pin(d))

    def test_changed_input_or_log(self):
        for err in ('frame','order','reply','clock','answer'):
            plan, log = deepcopy(self.plan),deepcopy(self.logs['2B'])
            if err=='frame':
                plan['requests'][0]['images'].reverse()
            if err=='order':
                log['calls'].reverse()
            if err=='reply':
                log['host'][0]['answer'] = pin('other')
            if err=='clock':
                log['host'][0]['wait_ns'] = 1
            if err=='answer':
                log['calls'][0]['logits'] = [0.,0.,0.,0.]
                log['calls'][0]['letter'] = 'B'
            self.assertRaises(ValueError,x.verify,'2B',log,plan)

    def test_independent_highest_only(self):
        d = dict(logits=[-1.,4.,4.,2.],letter='INVALID')
        self.assertEqual(second.winner(d),'INVALID')
        self.assertRaises(ValueError,second.winner,dict(d,letter='B'))
        plan = deepcopy(self.plan)
        plan['requests'][0]['text'] = plan['requests'][1]['text']+'x'
        self.assertRaises(ValueError,second.read_tools,plan,self.logs['8B'])

    def test_rotation_invariance_not_letter_invariance(self):
        letters = {k:'ABCD'[-m] for (*_,m,age),k in x.panels()['dev'][1].items()}
        c = a.contrasts('dev',letters)
        self.assertEqual(c['stability']['fresh']['identical_tool'],16)
        self.assertTrue(all(v['changed_tool']==0 for v in c['menus']))
        self.assertEqual(score.score('dev',letters)['views']['fresh']['all_rotations']['action_ok']['paired'],0)

    def test_second_reader_rejects_wrong_credits(self):
        items,tapes,_ = x.controls()[1]['dev']
        start = x.read(x.e.HERE/'dev.json.gz')
        selected = a.old.dispatch(items,'forward',start)
        doc = score.score('dev',self.answers['8B'],selected)
        args = items,tapes,self.plan,self.logs['8B'],start,a.old.api,doc
        second.independent(*args)
        doc['views']['fresh']['menus'][0]['forced']['witnessed'] += 1
        self.assertRaises(ValueError,second.independent,*args)

    def test_invalid_cannot_count_as_wait(self):
        _,_,g = x.controls()[1]['dev']
        for (_,goal,b),panel in g.items():
            v = score.decision(goal,b,panel,None)
            self.assertFalse(any(v[k] for k in second.PAIRED))
            self.assertTrue(v['invalid'])
            self.assertEqual(v['invalid_loss_witnessed'],panel['keep']['witnessed'])


if __name__=='__main__':
    unittest.main()
