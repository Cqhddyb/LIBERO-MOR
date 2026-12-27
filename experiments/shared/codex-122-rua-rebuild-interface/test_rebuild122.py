import unittest

import rebuild122 as build


class Reconstruction(unittest.TestCase):
    def test_frozen_scope(self):
        states,spec,cases = build.source()
        self.assertEqual([c.init for c in cases],[1,1,0,0,0,0])
        self.assertEqual([s['parent'] for s in states],[c.key for c in cases])
        for i in range(6):
            jobs = [j for j in spec['jobs'] if j['index']==i]
            self.assertEqual({j['query'] for j in jobs},{states[i]['query']})
            self.assertEqual(len(jobs),4)

    def test_no_substitute_frame(self):
        _,exam,_ = build.source()
        with self.assertRaises(ValueError):
            build.question(exam['jobs'][0],build.wire.synthetic(2))

    def test_both_skill_grants_and_matching_physics(self):
        state = build.source()[0][0]
        events = [dict(start=a,limit=b,end=b,reason='completed',remaining=280-b,returned=True,can_act=True)
                  for a,b in ((0,140),(140,240))]
        data = dict(prefix=state['jobs']['direct']['proof']['prefix'],target_mask=3,grants=events,captures=6,requests=6)
        build.control_check(state,data)
        for key,bad in [('captures',4),('prefix',data['prefix'][::-1]),('target_mask',2),('grants',events[:1])]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                build.control_check(state,dict(data,**{key:bad}))

class Submission(unittest.TestCase):
    def test_response_order_and_rejections(self):
        import score122 as s
        doc,_ = s.checked()
        rows = [dict(question=k,answer='A') for k in doc['questions']]
        self.assertEqual(s.score(rows),s.score(rows[::-1]))
        for bad in (rows[1:],rows+[rows[0]],rows[:-1]+[dict(rows[0],question='0'*64)]):
            with self.assertRaises(ValueError):
                s.score(bad)
        self.assertEqual(s.score(rows[:-1]+[dict(rows[-1],answer='A or B')])['pairs']['invalid_pair'],1)

    def test_visible_text_only(self):
        import agent122 as a
        self.assertEqual(a.text_rule('Latest user instruction (takes precedence): Finish placing the package.\n'
                                     'A: Raise the hand.\nB: Open the fingers.'),'B')
        with self.assertRaises(ValueError):
            a.predict(dict(rgb='',text='',answer='A'),'text')

    def test_published_controls(self):
        import score122 as s
        answers = s.reference_cards()
        for mode,n in [('first',(12,0,0)),('text',(24,12,6))]:
            card = answers[mode]
            keys = ('single','both_orders','all_four')
            self.assertEqual(tuple(card[k]['d'] for k in keys),(24,12,6))
            self.assertEqual(tuple(card[k]['n'] for k in keys),n)

    def test_answer_parser_rejects_duplicate_json_keys(self):
        import score122 as s
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = s.Path(tmp)/'test.jsonl'
            path.write_bytes(b'{"question":"q","answer":"A","answer":"B"}\n')
            with self.assertRaises(ValueError):
                s.read_submission(path)
