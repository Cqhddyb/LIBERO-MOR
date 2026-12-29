import unittest
from copy import deepcopy

import audit286 as a


class NegativeControl(unittest.TestCase):
    def test_no_graph_shortcut(self):
        phase = 'dev'
        order = a.plans()[phase]
        receipt = a.t.exam.read(a.HERE/'dev.json')
        a.check(phase,order,receipt)
        bad = deepcopy(receipt)
        bad['trials']['seed1']['wrong_pair'] = 0
        self.assertRaises(ValueError,a.check,phase,order,bad)
        order['frames'][0]['seed'] += 1
        self.assertRaises(ValueError,a.check,phase,order,receipt)

    def test_unchanged_score_is_not_unchanged_delivery(self):
        part = a.plans()['dev']
        _,refs = a.t.exam.panels()['dev']
        questions,_ = a.t.api.design(refs)
        answers = dict.fromkeys(questions,'D')
        for panels in a.counterfactual(refs,answers,part).values():
            for label in ('original_first','exchanged_first'):
                result = panels[label]
                self.assertEqual(result['correct'],panels['verified']['correct'])
                self.assertEqual(result['wrong_image'],16)
                self.assertEqual(result['same_valid_on_wrong_image'],16)
                self.assertEqual(result['different_on_wrong_image'],0)

    def test_independent_answers(self):
        # Invert the alias maps by hand and score both fault directions from raw logits.
        t = a.t
        report = a.recount()
        for phase,(_,refs) in t.exam.panels().items():
            log = t.exam.read(t.HERE/(phase+'.json.gz'))
            peaks = {r['question']:r['logits'] for r in log['calls']}
            for menu,tools in [('forward',('pp','pr','rp','rr')),('reversed',('rr','rp','pr','pp'))]:
                panel = report[phase]['panels'][menu]
                for sender,name in enumerate(('original_first','exchanged_first')):
                    total = diff = gains = losses = shared = 0
                    for r in refs:
                        desired = r['goal'][1::3]
                        options = []
                        for images in r['rgb']:
                            q = t.api.question(t.api.text(r['instruction'],menu),images)
                            v = peaks[q]
                            options.append(tools[v.index(max(v))] if v.count(max(v))==1 else None)
                        diff += int(options[0]!=options[1])
                        sent = options[sender]
                        shared += int(sent==desired==desired[::-1])
                        for i,truth in enumerate((desired,desired[::-1])):
                            total += int(sent==truth)
                            gains += int(sent==truth and options[i]!=truth)
                            losses += int(sent!=truth and options[i]==truth)
                    stats = panel[name]
                    self.assertEqual((total,diff,gains,losses,shared),tuple(stats[k] for k in
                                     ('correct','different_on_wrong_image','gain','loss','shared_both')))


if __name__=='__main__':
    unittest.main()
