"""Invented credentials, examples and answers. No simulator, inference or camera bytes."""
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_role_pairs as r


def example():
    def pair(i,a,b):
        return dict(reset=r.pin([i,'state']),front=r.pin([i,'rgb']),mask=r.pin([i,'mask']),
                    objects=[a,b],pixels=[12,55])
    training = [dict(pair(0,'apple','cup'),take='apple',protect='cup',count=2),
                dict(pair(1,'apple','box'),take='apple',protect=None,count=1)]
    starts = [dict(pair(i,*names),requests=[r.pin([i,'ask',n]) for n in names]) for i,names in
              enumerate([('cup','box'),('box','cup'),('apple','cup')],2)]
    stage = dict(name='synthetic',complete=True,expected=3,source=r.pin('source demo'),examples=training)
    p = dict(version=r.VERSION,actor=r.pin('toy actor'),operation='select one object',training=stage,pairs=starts)
    q = [dict(front=x['front'],request=k) for x in starts for k in x['requests']]
    rows = [dict(x,side=s) for x,s in zip(q,(-1,1,1,1,'abstain',None),strict=True)]
    l = dict(version=r.VERSION,actor=p['actor'],plan=r.pin(p),source=r.pin('demo answers'),answers=rows[::-1])
    return p,l


def grade(p,l):
    l['plan'] = r.pin(p)
    return r.score(p,r.pin(p),l,r.pin(l))


class Audit(unittest.TestCase):
    def test_demo(self):
        p,l = example()
        card = grade(p,l)
        self.assertEqual([card['exposure'][k]['role'] for k in ('apple','cup','box')],
                         ['target_supervision','protected_visible','incidental_visible'])
        self.assertEqual(card['requests'],dict(planned=6,correct=3,wrong=1,abstain=1,missing=1,correct_bounds=[3,4]))
        self.assertEqual(card['starts']['both_correct_bounds'],[1,1])
        self.assertEqual(card['starts']['same_slot'],1)
        self.assertIsNone(card['physical_score'])
        self.assertIn('new_pair:incidental_visible+protected_visible',card['by_pair'])
        self.assertIn('seen_pair:protected_visible+target_supervision',card['by_pair'])

    def test_no_ledger(self):
        p,l = example()
        p['training']=None
        x = grade(p,l)
        self.assertEqual(set(x['by_role']),{'unknown'})
        self.assertIsNone(x['exposure']['apple']['counts']['visible'])

    def test_partial_stage(self):
        p,l = example()
        p['training'].update(complete=False,expected=4)
        x = grade(p,l)['exposure']
        self.assertEqual(x['cup']['role'],'unknown')
        self.assertEqual(x['cup']['counts']['protected'],2)
        self.assertIsNone(x['box']['counts']['target'])
        self.assertEqual(x['apple']['role'],'target_supervision')

    def test_low_visibility(self):
        p,l = example()
        for x in p['training']['examples']:
            x['pixels'][1]=11
        x = grade(p,l)['exposure']
        self.assertEqual(x['box']['role'],'below_visibility_floor')
        self.assertEqual(x['cup']['role'],'protected_no_visible_label')
        p['pairs'][0]['pixels'][0]=11
        with self.assertRaises(ValueError):
            grade(p,l)

    def test_all_answer_patterns(self):
        for a,b in product((-1,1,'abstain',None),repeat=2):
            p,l = example()
            p['pairs']=p['pairs'][:1]
            l['answers'] = l['answers'][-2:]
            l['answers'][1]['side'],l['answers'][0]['side'] = a,b
            z = grade(p,l)['starts']
            expected = [int((a==-1 or a is None and fill) and (b==1 or b is None and fill)) for fill in (0,1)]
            self.assertEqual(z['both_correct_bounds'],expected)
            self.assertEqual(z['both_reversed'],int((a,b)==(1,-1)))
            self.assertEqual(sum(z[k] for k in ('both_reversed','same_slot','both_correct','abstention','missing')),1)

    def test_wrong_counts(self):
        for n in (True,0,2,5):
            p,l = example()
            p['training']['expected'] = n
            with self.assertRaises(ValueError):
                grade(p,l)

    def test_invalid_answer(self):
        for update in (dict(side=True),dict(side=0),dict(side=1.),dict(success=True),dict(front=r.pin('other'))):
            p,l = example()
            l['answers'][0].update(update)
            with self.assertRaises(ValueError):
                grade(p,l)

    def test_leaks(self):
        for attr in ('reset','front'):
            for index in (0,1):
                p,l = example()
                p['pairs'][index][attr]=p['training']['examples'][0][attr]
                with self.assertRaises(ValueError):
                    grade(p,l)
        p,l = example()
        p['pairs'][1]['front']=p['pairs'][0]['front']
        with self.assertRaises(ValueError):
            grade(p,l)

    def test_wrong_answer_identity(self):
        for change in ('drop','duplicate','actor','seal'):
            p,l = example()
            with self.assertRaises(ValueError):
                if change=='drop':
                    l['answers'].pop()
                if change=='duplicate':
                    l['answers'][1]=l['answers'][0]
                if change=='actor':
                    l['actor']=r.pin('other')
                if change=='seal':
                    r.score(p,r.pin(p),l,r.pin('stale'))
                else:
                    grade(p,l)

    def test_duplicate_source(self):
        p,l = example()
        stage = p['training']
        stage['examples'].append(stage['examples'][1])
        stage['expected'] += 1
        with self.assertRaises(ValueError):
            grade(p,l)

    def test_protected_is_target(self):
        p,l = example()
        p['training']['examples'][0]['protect']='apple'
        with self.assertRaises(ValueError):
            grade(p,l)

    def test_io(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'a.json'
            path.write_text('{"a":1,"a":2}',encoding='ascii')
            with self.assertRaises(ValueError):
                r.read(path)
            with self.assertRaises(FileExistsError):
                r.save(path,{})


if __name__=='__main__':
    if sys.argv[1:]==['example']:
        plan,answers=example()
        r.save(HERE/'plan.demo.json',plan)
        r.save(HERE/'answers.demo.json',answers)
        print(r.pin(plan),r.pin(answers))
    else:
        unittest.main()
