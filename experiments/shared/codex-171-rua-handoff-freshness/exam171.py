"""Check new receipts with the original decision endpoints; do not re-issue current packets."""
import sys

import panel171 as panel
from panel171 import HERE, encode, need, old, sha, skill, tree
sys.path.insert(0, str(HERE.parent/'codex-164-rua-intent-format'))
from exam164 import MenuSession, matched
import vla_diag_rua_intent_format as cli

PIN = '0453a5cece83ac4ed1ee8c5d202685349430de6ab04361f1a00761b9220b7d1d'
MODELS = old.MODELS


class FreshSession(MenuSession):
    def images(self,archive):
        return panel.images(archive)

    def keys(self,part):
        # A new external worker must answer all 100 packets including the controls.
        # Only the two archived endpoints may reuse prior receipts via the pilot/rest route.
        if part == 'all':
            spec = panel.frozen()[0]
            need(sha(encode(spec)) == self.pin, 'unexpected question set')
            return sorted(spec['inputs'])
        return super().keys(part)

    def verify(self,model,part,doc,images=None):
        need(model in MODELS and part in ('pilot','rest') and set(doc)=={'model','part','roster','gate','calls','rows'}
             and (doc['model'],doc['part'],doc['roster']) == (model,part,self.pin), 'wrong model, part or session')
        identity = old.x.gate(model,doc['gate'])
        need(identity == old.GATE, 'synthetic output changed since the original run')
        self.validate_rows(doc['rows'],part,images)
        inputs = panel.frozen()[0]['inputs']
        for call,row in zip(doc['calls'],doc['rows'],strict=True):
            k = row['question']
            old.f.e.check_call(call,2,k,inputs[k]['prompt'],row['packet'])
            need(call['answer'] == row['answer'] == row['word'] and call['local_ns']<=row['wait_ns'],
                 'call and reply differ')
        return identity

    def build(self,pilot,rest):
        pin = self.pilots(pilot)
        need(set(rest) == set(MODELS), 'expected two planners')
        matched(rest)
        baseline = old.check()
        original = skill.read(old.HERE/'responses.json')
        results = {}
        for model in MODELS:
            self.verify(model,'rest',rest[model])
            _, prior = old.join(model,original[model])
            answers = {k:prior[k] for k in panel.frozen()[0]['reused']}
            calls = pilot[model]['calls'] + rest[model]['calls']
            for call in calls:
                k = call['question']
                need(k not in answers, 'repeated inference')
                answers[k] = call['answer']
            report = panel.score(answers)
            for split in ('dev','transfer'):
                before = baseline['models'][model]['report'][split]['arms']['intact']
                now = report[split]['arms']['current']
                need(all(before[k] == now[k] for k in ('appropriate_both','normal','blocked')),
                     'current condition changed')
            results[model] = dict(report, transcript=sha(encode(answers)), new_calls=len(calls),
                                  reused=len(answers)-len(calls),input_tokens=sum(c['input_tokens'] for c in calls),
                                  output_tokens=sum(c['tokens'] for c in calls))
        return dict(version=panel.VERSION, pilot=pin, rest=sha(encode(rest)),
                    old_ledger=baseline['ledger'], results=results)


session = FreshSession(panel,PIN)
