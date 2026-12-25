from dataclasses import replace
import unittest
import note_exam as e


class Notes(unittest.TestCase):
    def test_no_answer_conditioned_read(self):
        cases,old,jobs,_=e.schedule()
        self.assertEqual(len(set(j.key for j in jobs)),32)
        self.assertEqual(len(old),16)
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            self.assertNotEqual(a.pin,b.pin)
            self.assertEqual(a.case,b.case)
            for j in (a,b):
                other=replace(j,case=replace(j.case,swap=1-j.case.swap))
                self.assertIn(other,jobs)
                for c in (None,*e.TOOLS):
                    self.assertEqual(j.prompt(c).replace(j.note.text,j.case.lesson.text),e.exam.prompt(j.case,c))
            with self.assertRaises(ValueError):replace(a,pin=b.pin).prompt()

    def test_no_credit_for_invalid(self):
        b=[(0,'PLATE','DONE',not (n%2)) for n in range(16)]
        v=e.stats([(0,'INVALID','NONE',False)]*16,b)
        self.assertEqual(v['all']['no_declaration'],16)
        self.assertEqual(v['all']['invalid'],16)
        self.assertEqual(v['vs_none']['loss'],8)
        self.assertEqual(v['both_updates'],0)
        with self.assertRaises(ValueError):e.stats(b[:4],b)


if __name__=='__main__':unittest.main()
