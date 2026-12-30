from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam290 as e
from exam290 import api
import vla_diag_rua_feedback_score as score
from recount290 import recount


def fixture():
    items = []
    for i,g in enumerate(api.GOALS):
        r = dict(slot=0,goal=g,scene='synthetic',keys=['0'*64,'1'*64],rgb=[None,['a'*64,'b'*64]],
                 instruction='put the cup in the '+('tray' if not i else 'basket'))
        row = dict(views=[dict(tick=k,rgb=[e.pin((i,k,c)) for c in (0,1)],capture=e.pin((i,k))) for k in (220,280)])
        atoms = {k:'0'*560 for k in ('ap','ar','bp','br')}
        atoms[g[:2]]='0'*270+'3'*290
        atoms[g[-2:]]='0'*550+'3'*10
        items.append((r,row,dict(atoms=atoms,fingers={str(k):'0'*560 for k in range(5)})))
    return items


def answers(items):
    _,mapping = api.design(items)
    reply = {}
    for (_,g,branch,menu,age),key in mapping.items():
        correct = 'continue' if g==branch else 'misplaced'
        action = correct if age=='fresh' else 'continue'
        reply[key] = api.v.LETTERS[api.MENUS[menu].index(action)]
    return reply


class Score(unittest.TestCase):
    def test_perfect(self):
        items = fixture()
        a = answers(items)
        card = score.score(items,a)
        early = card['menus']['forward']['before_release']
        self.assertEqual(early['fresh_vs_this']['instruction'],dict(gained=2,lost=0,retained=0))
        self.assertEqual(card['correct_under_both_menus']['fresh']['squares'],1)
        self.assertEqual(early['failed_let_through'],2)
        doc = dict(calls=[dict(question=k,logits=[float(x==letter) for x in 'ABCD']) for k,letter in a.items()])
        recount(items,doc,card)

    def test_tie_and_review(self):
        items = fixture()
        a = dict.fromkeys(answers(items),'INVALID')
        card = score.score(items,a)['menus']['forward']['fresh']
        self.assertEqual((card['invalid_strict'],card['interrupted_strict'],card['invalid']),(2,0,4))
        card = score.score(items,dict.fromkeys(a,'D'))['menus']['forward']['fresh']
        self.assertEqual((card['invalid_strict'],card['interrupted_strict'],card['reported_wrong_bin']),(0,2,0))

    def test_physical_not_command(self):
        items = fixture()
        a = answers(items)
        items[0][2]['fingers']['2']='0'*279+'1'+'0'*280
        card = score.score(items,a)['menus']['forward']['fresh']
        self.assertEqual(card['instruction'],dict(total=2,eligible=0,both=0))
        self.assertEqual(card['unresolved'],2)
        self.assertEqual(card['strict_let_through'],2)

    def test_missing(self):
        items = fixture()
        a = answers(items)
        a.popitem()
        with self.assertRaises(ValueError):
            score.score(items,a)
