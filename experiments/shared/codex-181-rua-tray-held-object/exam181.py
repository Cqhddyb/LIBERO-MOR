"""Issue a new RGB question once. An external worker supplies its own gray controls."""
from functools import lru_cache
import panel181 as panel
from panel181 import encode, need, sha, skill, tree
import card168 as previous
from exam164 import MODELS, MenuSession, gate, matched
import vla_diag_rua_intent_format as cli

PIN = '6d564a2b50606fe3e8806fd9acf1fd7f0593f124c21f8fd8d5f541ac51b7a71a'


class TraySession(MenuSession):
    def images(self,archive):
        return panel.images(archive)

    def keys(self,part):
        rgb = super().keys(part)
        # New workers must not inherit controls measured on a different endpoint.
        return rgb+self.panel.frozen()[0]['controls'] if part=='all' else rgb


session = TraySession(panel,PIN)
seal = session.seal
dispatch = session.dispatch


def control(letter):
    return dict(version=panel.VERSION,roster=PIN,answers=dict.fromkeys(session.keys('all'),letter))


@lru_cache(None)
def reference():
    first,rest = previous.load()
    previous.x.build(first,rest)
    controls = panel.frozen()[0]['controls']
    data = {tree.pixel_id(panel.base.GRAY):panel.base.p.f.GRAY*2}
    out = {}
    for model in MODELS:
        rows = {r['question']:r for r in first[model]['rows']+rest[model]['rows']}
        stored = [rows[k] for k in controls]
        for k,r in zip(controls,stored,strict=True):
            need(sha(panel.packet(k,data)[:-1])==r['packet'],'nonidentical gray question')
        out[model] = (gate(model,first[model]['gate']),stored)
    return out


def pilots(docs):
    pin = session.pilots(docs)
    for model in MODELS:
        need(gate(model,docs[model]['gate'])==reference()[model][0],'different endpoint')
    return pin


def build(first,rest,images=None):
    pin = pilots(first)
    matched(rest)
    results = {}
    for model in MODELS:
        identity,controls = reference()[model]
        a,b = first[model],rest[model]
        need(session.verify(model,'pilot',a,images)==session.verify(model,'rest',b,images)==identity,
             'changed endpoint or control provenance')
        new = a['rows']+b['rows']
        transcript = cli.transcript(new+controls,session)
        report = cli.score(transcript,session)
        calls = a['calls']+b['calls']
        results[model] = dict(report,fresh=len(new),reused_gray=len(controls),gray_receipts=sha(encode(controls)),
                              fresh_input_tokens=sum(c['input_tokens'] for c in calls),
                              fresh_output_tokens=sum(c['tokens'] for c in calls),
                              fresh_local_ns=sum(c['local_ns'] for c in calls),
                              fresh_wait_ns=sum(r['wait_ns'] for r in new))
    return dict(version=panel.VERSION,pilot=pin,rest=sha(encode(rest)),results=results)
