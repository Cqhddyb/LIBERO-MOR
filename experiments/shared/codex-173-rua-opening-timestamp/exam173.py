"""Isolated timestamp questions, including a transcript join with the verified 171 baseline."""
from functools import lru_cache

import panel173 as panel
from panel173 import HERE, encode, need, old, prior, sha, skill, tree
from exam164 import MenuSession, matched
from exam171 import cli, MODELS

PIN = '3db2e76bb6ba03dc78f4c27861f6047193906aba8df4e4118f0af403f59cd8b2'


@lru_cache(None)
def reused():
    archived = prior.checked()
    a,b = prior.load()
    originals = skill.read(old.HERE/'responses.json')
    out = {}
    for m in MODELS:
        _,base = old.join(m,originals[m])
        answers = {k:base[k] for k in panel.age.frozen()[0]['reused']}
        for r in a[m]['calls']+b[m]['calls']:
            need(r['question'] not in answers,'duplicate historical request')
            answers[r['question']] = r['answer']
        need(sha(encode(answers))==archived['results'][m]['transcript'],'changed parent transcript')
        out[m] = {k:answers[k] for k in panel.frozen()[0]['reused']}
    return out,archived


class TimestampSession(MenuSession):
    def keys(self,part):
        if part=='all':
            spec = panel.frozen()[0]
            need(sha(encode(spec))==self.pin,'unknown roster')
            return sorted(spec['inputs'])
        return super().keys(part)

    def images(self,archive):
        data = super().images(archive)
        need(encode(panel.build(data)[0])==encode(panel.frozen()[0]),'observation provenance mismatch')
        return data

    def verify(self,model,part,doc,images=None):
        need(model in MODELS and part in ('pilot','rest') and set(doc)=={'model','part','roster','gate','calls','rows'}
             and (doc['model'],doc['part'],doc['roster'])==(model,part,self.pin),'wrong endpoint or partition')
        gate = old.x.gate(model,doc['gate'])
        need(gate==old.GATE,'changed reference behavior')
        self.validate_rows(doc['rows'],part,images)
        spec = panel.frozen()[0]
        for call,row in zip(doc['calls'],doc['rows'],strict=True):
            k = row['question']
            old.f.e.check_call(call,2,k,spec['inputs'][k]['prompt'],row['packet'])
            need(call['answer']==row['answer']==row['word'] and call['local_ns']<=row['wait_ns'],
                 'reply or time mismatch')
        return gate

    def build(self,pilot,rest):
        pin = self.pilots(pilot)
        matched(rest)
        earlier,original = reused()
        results = {}
        for m in MODELS:
            self.verify(m,'rest',rest[m])
            answers = earlier[m].copy()
            calls = pilot[m]['calls']+rest[m]['calls']
            for r in calls:
                need(r['question'] not in answers,'duplicate query')
                answers[r['question']] = r['answer']
            report = panel.score(answers)
            for split in ('dev','transfer'):
                for arm in panel.ARMS[:2]:
                    row = original['results'][m][split]['arms'][arm]
                    need(all(row[k]==v for k,v in report[split]['arms'][arm].items()),'historical result changed')
            results[m] = dict(report,transcript=sha(encode(answers)),new_calls=len(calls),reused=len(earlier[m]),
                              input_tokens=sum(c['input_tokens'] for c in calls),output_tokens=sum(c['tokens'] for c in calls))
        return dict(version=panel.VERSION,pilot=pin,rest=sha(encode(rest)),parent=panel.PARENT,results=results)


session = TimestampSession(panel,PIN)
