import unittest
import experience_exam as e


def reply(k,text,pins,answer):
    return dict(query=e.worker.identity(k,text,pins),choice=answer,ms=.01,tokens=2,response='a'*64)


def fixture():
    cases,_=e.bank.schedule()
    pins=e.pins()
    rows=[]
    for case in cases:
        before=pins[case.init,e.bank.ROUTES[0]]['before']
        choice=e.TOOLS[case.order] if case.lesson.arm=='none' else e.TOOLS[case.order^case.swap]
        if case.lesson.arm=='direct' and case.swap: choice='INVALID'
        route=dict(reply=reply(1,e.prompt(case),before,choice),reused=False,wait_ns=40000)
        decl=None
        if choice in e.TOOLS:
            after=pins[case.init,e.bank.ROUTES[e.TOOLS.index(choice)]]['after']
            decl=dict(reply=reply(3,e.prompt(case,choice),after,'DONE'),reused=False,wait_ns=40000)
        rows.append(dict(key=e.key(case),route=route,declaration=decl))
    return cases,rows


class Exam(unittest.TestCase):
    def test_wrong_branch_and_missing_answer(self):
        cases,rows=fixture()
        sums=e.count(cases,rows)['by_arm']
        self.assertEqual(sums['none']['all']['false_done'],8)
        self.assertEqual(sums['none']['both_updates_correct'],0)
        self.assertEqual(sums['direct']['all']['no_declaration'],8)
        self.assertEqual(sums['prerequisites']['both_updates_correct'],8)
        self.assertEqual(sums['prerequisites']['vs_none']['gain'],8)
        bad=next(r for r in rows if r['declaration'] is None)
        bad['declaration']=rows[0]['declaration']
        with self.assertRaises(ValueError): e.count(cases,rows)

    def test_exposure_and_recount(self):
        cases,rows=fixture()
        for c in cases:
            p=e.prompt(c)
            self.assertNotIn(c.lesson.pin,p)
            self.assertNotIn(c.goal,p)
            self.assertNotIn('strict',p)
        with self.assertRaises(ValueError): e.count(cases,rows[::-1])
        rows[0]['declaration']['reply']['query']='0'*64
        with self.assertRaises(ValueError): e.count(cases,rows)

    def test_archive_is_not_the_current_gpu_launcher(self):
        self.assertEqual(e.implementation(),'915ba70bc83cf19e2619c6b04fd88fffafdfa90ce8c7af64b4827dec049c6a0d')
        self.assertNotEqual(e.implementation(e.HERE),e.implementation())

    def test_wire_and_gate(self):
        pairs=[]
        for k in (1,3):
            _,text,rgb=e.worker.synthetic(k)
            self.assertEqual(e.worker.unpack(e.worker.pack(k,text,rgb))[1],text)
            r=reply(k,text,e.worker.rgb_pins(rgb),'INVALID')
            pairs.append([r,r.copy()])
        e.worker.audit(e.worker.INFO,pairs)
        with self.assertRaises(ValueError): e.worker.audit(dict(e.worker.INFO,device='GPU'),pairs)
        pairs[1][1]['choice']='DONE'
        with self.assertRaises(ValueError): e.worker.audit(e.worker.INFO,pairs)
        with self.assertRaises(ValueError): e.worker.pack(2,'instruction',rgb)


if __name__=='__main__':unittest.main()
