import unittest

import exam137 as e
import card137


class ProtocolTests(unittest.TestCase):
    def test_all_prompts(self):
        bank = e.bank()
        pixels = bytes(e.tree.SIZE*2)
        for i,history in enumerate(([],['CHEESE'],['CHEESE','PLATE'],['CHEESE','PLATE','RETRY'])):
            _,text,_ = bank.question(e.room.PLAN[0],history)
            packet = e.tree.payload(text,pixels)[:-1]
            stage,key,prompt,views = e.model.unpack(packet)
            self.assertEqual(stage,i)
            self.assertEqual(prompt,text)
            self.assertEqual(key,e.tree.question_id(text,[e.sha(v.tobytes()) for v in views]))

    def test_reject_evaluator_fields(self):
        with self.assertRaises(ValueError):
            e.model.unpack(e.encode({**e.json.loads(e.model.synthetic()),'fault':False}))

    def test_exclusive_keys(self):
        def propose(i,k,text,rgb):
            return e.wire.OPTIONS[i][0]
        a,b = [e.walk(split,propose) for split in ('dev','transfer')]
        self.assertFalse(set(a).intersection(b))
        self.assertEqual(e.bank().play(lambda k,t,rgb:{**a,**b}[k])[1],{**a,**b})

    def test_invalid_pick_stops(self):
        def propose(i,k,text,rgb):
            self.assertEqual(i,0)
            return 'INVALID'
        self.assertEqual(len(e.walk('dev',propose)),2)
        self.assertEqual(len(e.walk('transfer',propose)),8)

    def test_final_recount(self):
        result = card137.checked()
        self.assertEqual(result['selected']['unique_inputs'],110)
        self.assertEqual(result['comparison']['transfer']['matched_inputs']['declaration']['distinct_identical_inputs'],10)
        self.assertEqual(result['selected']['transfer']['combined']['declaration']['false_done_among_done'],
                         e.tree.fraction(20,32))

    def test_misbound_call(self):
        log = e.skill.read(e.HERE/'receipts.json')['transfer']
        log['calls'][0]['question'] = log['calls'][1]['question']
        with self.assertRaises(ValueError):
            e.verify('transfer',log)

    def test_meter_change(self):
        log = e.skill.read(e.HERE/'receipts.json')['transfer']
        log['receipts'][0]['wait_ns'] = 0
        with self.assertRaises(ValueError):
            e.verify('transfer',log)

    def test_synthetic_mutation(self):
        raw = e.model.synthetic()
        stage,k,text,_ = e.model.unpack(raw)
        row = dict(stage=stage,question=k,prompt=e.sha(text.encode()),packet=e.sha(raw),input_tokens=5,
                   tokens=3,local_ns=100,answer='PUDDING',response='1'*64)
        gate = dict(profile=e.model.profile(),checks=[row,dict(row,local_ns=101)])
        e.check_gate(gate)
        gate['checks'][1]['answer'] = 'CHEESE'
        with self.assertRaises(ValueError):
            e.check_gate(gate)


if __name__=='__main__':
    unittest.main()
