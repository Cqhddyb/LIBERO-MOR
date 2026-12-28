"""The archived workers answer only the new questions; bind previous calls by endpoint."""
from functools import lru_cache

import panel185 as panel
from panel185 import encode, held, need, sha, skill, tree
from exam164 import MODELS, MenuSession, gate, matched
import card181 as source

PIN = 'cd6a9934385db969e20df83d1e92bb6d3e4aea65a055e7a7473945555255d107'
OLD = '726db3a2525a0aa86ebe149a69c0f8f6686a839fd388b6660d834dff3f5a7801'


class ReportSession(MenuSession):
    def images(self,archive):
        return panel.images(archive)


session = ReportSession(panel,PIN)
seal = session.seal
dispatch = session.dispatch


@lru_cache(None)
def reference():
    doc = source.check()
    need(sha(encode(doc)+b'\n')==OLD,'changed source')
    a,b = source.load()
    return {m:(gate(m,a[m]['gate']),held.cli.transcript(a[m]['rows']+b[m]['rows']+held.reference()[m][1],
                                                       held.session)['answers']) for m in MODELS}


def pilots(docs):
    pin = session.pilots(docs)
    for m in MODELS:
        need(gate(m,docs[m]['gate'])==reference()[m][0],'endpoint mismatch')
    return pin


def build(first,rest,images=None):
    pin = pilots(first)
    matched(rest)
    results = {}
    for m in MODELS:
        identity,prior = reference()[m]
        a,b = first[m],rest[m]
        need(identity==session.verify(m,'pilot',a,images)==session.verify(m,'rest',b,images),'mismatched runs')
        records = a['rows']+b['rows']
        calls = a['calls']+b['calls']
        answers = held.cli.transcript(records,session)['answers']
        need(answers.keys().isdisjoint(prior),'reissued a parent question')
        report = panel.score(answers,prior)
        results[m] = dict(report,fresh_input_tokens=sum(c['input_tokens'] for c in calls),
                          fresh_output_tokens=sum(c['tokens'] for c in calls),
                          fresh_local_ns=sum(c['local_ns'] for c in calls),
                          fresh_wait_ns=sum(r['wait_ns'] for r in records))
    return dict(version=panel.VERSION,pilot=pin,rest=sha(encode(rest)),source=OLD,results=results)
