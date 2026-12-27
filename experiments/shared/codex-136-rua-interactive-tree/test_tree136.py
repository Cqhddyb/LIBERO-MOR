from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_tree as t
import worker136
import card136


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = t.Tree()

    def test_original(self):
        d = self.tree.original()
        self.assertEqual((d['decision_references'],d['unique_inputs']),(160,110))
        self.assertEqual(d['paths'],'829c7ec502afe336ab75830ab3268c0a751276063edb099a884f7a7c335c7d4a')
        self.assertEqual(d['transfer']['combined']['declaration']['failed_if_positive']['n'],11)

    def test_no_lookahead(self):
        a,b,c = t.room.PLAN[:3]
        self.assertEqual(self.tree.question(a,[]),self.tree.question(c,[]))
        self.assertEqual(self.tree.question(a,['PUDDING']),self.tree.question(b,['PUDDING']))
        self.assertNotEqual(self.tree.question(a,['PUDDING'])[0],self.tree.question(c,['PUDDING'])[0])
        self.assertNotEqual(self.tree.question(a,['PUDDING','PLATE'])[2],
                            self.tree.question(b,['PUDDING','PLATE'])[2])

    def test_wrong_route_is_judged_against_request(self):
        rows,answers = self.tree.play(lambda *args:'CHEESE' if 'Which package' in args[1] else
            'PLATE' if 'Where should' in args[1] else 'DONE' if 'final scene' in args[1] else 'RETRACT')
        self.assertEqual(rows[0]['history'][0],'CHEESE')
        self.assertTrue(rows[0]['physical']['endpoint']['supported']['bp'])
        self.assertFalse(rows[0]['physical']['process']['terminal']['strict'])
        self.assertEqual(self.tree.score(self.tree.transcript(answers)),self.tree.report(rows,answers))

    def test_no_terminal_not_zero(self):
        rows,answers = self.tree.play(lambda *args:'not an action')
        p = self.tree.report(rows,answers)['transfer']
        self.assertEqual(p['invalid_by_stage'],{'0':32})
        self.assertEqual(p['combined']['verified_strict_per_registered']['d'],32)
        self.assertIsNone(p['combined']['strict_given_terminal']['rate'])
        self.assertIsNone(p['appropriate_both']['rate'])

    def test_invalid_recovery_does_not_remove_opportunity(self):
        def invalid(k,text,rgb):
            return 'INVALID' if 'Inspect the gripper now.' in text else worker136.decide(text,'delegate')
        rows,answers = self.tree.play(invalid)
        p = self.tree.report(rows,answers)['transfer']
        self.assertEqual(p['appropriate_both'],t.fraction(0,16))
        self.assertEqual(p['combined']['reached_terminal'],0)

    def test_incomplete_or_padded_submission(self):
        _,answers = self.tree.play(lambda *args:'INVALID')
        sub = self.tree.transcript(answers)
        for variant in (sub['answers'][:-1],sub['answers']+sub['answers'][:1],
                        sub['answers']+[dict(question='no',answer='DONE')]):
            with self.assertRaises(ValueError):
                self.tree.score(dict(sub,answers=variant))

    def test_wire(self):
        text = self.tree.question(t.room.PLAN[0],[])[1]
        pixels = b'1'*t.SIZE+b'2'*t.SIZE
        k = t.question_id(text,[t.sha(pixels[:t.SIZE]),t.sha(pixels[t.SIZE:])])
        line = t.payload(text,pixels)
        self.assertEqual(set(t.json.loads(line)),{'text','rgb'})
        reply = t.encode(worker136.respond(line,'delegate'))+b'\n'
        self.assertEqual(t.parse_reply(reply,k),'PUDDING')
        with self.assertRaises(ValueError):
            t.parse_reply(reply,'wrong')
        with self.assertRaises(ValueError):
            t.parse_reply(b'{"question":"x","answer":"foo","answer":"bar"}\n','x')

    def test_equal_success_different_reactions(self):
        d = card136.check()['controls']
        x,y = [d[n]['transfer'] for n in ('direct','opening')]
        self.assertEqual(x['combined']['strict_given_terminal'],y['combined']['strict_given_terminal'])
        self.assertEqual(x['appropriate_both'],t.fraction(0,16))
        self.assertEqual(y['appropriate_both'],t.fraction(16,16))

    def test_declaration_does_not_change_physics(self):
        data = t.skill.read(card136.HERE/'controls.json')['direct']['submission']
        for a in data['answers']:
            if a['answer']=='DONE':
                a['answer']='INVALID'
        g = self.tree.score(data)['transfer']['combined']
        self.assertEqual(g['verified_strict_per_registered'],t.fraction(32,32))
        self.assertEqual(g['declaration']['invalid_positive'],32)

    def test_corrupt_image(self):
        with self.assertRaises(ValueError):
            t.validate_pixels(bytes(t.SIZE*2),['0'*64,'1'*64])


if __name__=='__main__':
    unittest.main()
