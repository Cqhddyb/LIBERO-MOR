"""Cross-check reachability from raw tick strings and literal option text, without peer calls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score296 as s
from score296 import h,x


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = x.controls()[1]
        cls.panel = x.preflight()
        cls.ref = {k:s.reference(k) for k in x.PHASES}

    def test_pins(self):
        self.assertEqual(x.pin(self.panel),x.pin(x.read(x.HERE/'panel.json')))
        self.assertEqual(x.pin(self.ref),x.pin(x.read(x.HERE/'controls.json')))

    def test_counterfactuals(self):
        for phase in x.PHASES:
            plan,ids = x.panels()[phase]
            prompts = {q['key']:q['text'] for q in plan['requests']}
            for ref,_,_ in self.data[phase][0]:
                slot,g = ref['slot'],ref['goal']
                for m in range(4):
                    for age in x.VIEWS:
                        left,right = [ids[slot,g,b,m,age] for b in ('ap-br','ar-bp')]
                        self.assertEqual(left==right,age=='reset')
                        self.assertEqual(prompts[left],prompts[right])
                        lines = prompts[left].splitlines()
                        self.assertEqual(lines[-6],'User: '+ref['instruction']+'.')
                        self.assertEqual(len(lines[-5:-1]),4)
                        for letter,line in zip('ABCD',lines[-5:-1],strict=True):
                            self.assertTrue(line.startswith(letter+': '))
                            retry = 'Flip the first delivery' in line
                            dest = 'r' if line.endswith('basket.') else 'p'
                            self.assertEqual(h.decode(letter,m),(retry,dest))

    def test_ceiling_from_each_tape(self):
        for phase,(_,tapes,_) in self.data.items():
            feasible = set()
            for i,row in enumerate(tapes):
                d = row['physical']
                f,atoms = d['streams']['fingers'],d['streams']['atoms']
                if any(ch!='0' for seq in f.values() for ch in seq[-10:]):
                    continue
                if any(d['events'][k][2] is None for k in ([0,1,2] if i%4>=2 else [0,2])):
                    continue
                for goal in ('ap-br','ar-bp'):
                    want = set(goal.split('-'))
                    if all(atoms[k].endswith('3'*10) for k in want) and not any(
                            c in '13' for k in set(atoms)-want for c in atoms[k][-10:]):
                        feasible.add((i//8,goal,(i//4)%2))
            paired = {(i,g) for i,g,j in feasible if (i,g,1-j) in feasible}
            full = {i for i,g in paired if (i,'ap-br') in paired and (i,'ar-bp') in paired}
            self.assertEqual(self.panel[phase]['witnessed'],dict(any_arm=len(feasible),paired=len(paired),
                                                                     both_instructions=len(full)))
            self.assertEqual(self.ref[phase]['privileged_state']['views']['fresh']['all_rotations']['correct_witnessed'],
                             dict(placements=len(feasible),paired=len(paired),both_instructions=len(full)))

    def test_instruction_alone(self):
        y = self.ref['transfer']['wait_and_follow_text']['views']['fresh']
        for menu in y['menus']:
            q = menu['forced']
            self.assertEqual((q['second_ok'],q['witnessed'],q['captured_witnessed']),(584,280,0))
        self.assertEqual(y['all_rotations']['witnessed']['paired'],0)
        self.assertEqual(self.ref['transfer']['privileged_state']['views']['reset'],y)

    def test_omitted_or_invalid(self):
        answers = {q['key']:'INVALID' for q in x.plan('dev')['requests']}
        selected = {(k[0],k[1]):'INVALID' for k in self.data['dev'][2]}
        first = s.score('dev',answers,selected)['views']['fresh']['menus'][0]
        self.assertEqual((first['forced']['invalid'],first['selected_forward']['no_dispatch']),(16,8))
        self.assertIsNone(first['selected_forward']['counts'])
        self.assertEqual(first['forced']['witnessed'],0)
        answers.popitem()
        self.assertRaises(ValueError,s.score,'dev',answers)

    def test_intent_is_not_a_file_id(self):
        (a,row,data),b = self.data['dev'][0][:2]
        self.assertRaises(ValueError,x.design,[(dict(a,keys=b[0]['keys']),row,data),b])
        self.assertRaises(ValueError,x.design,[(dict(a,rgb=list(reversed(a['rgb']))),row,data),b])


if __name__=='__main__':
    unittest.main()
