"""Check the published opportunity counts offline. Never install this reader on the participant."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import roster332 as r
from roster332 import pin, need, reference, panel

SCHEDULE = '42287fa1250b987250883b7bccf57c1f13fd36dc162fc9e18d9b5eed44e49026'
CONTROLS = 'dd4d71703f80be5137e066932a28ad1126aff53a20259fab31fcfd87007e8260'
CARD = '11df651e3e0d5190d9ebb3aa35ed317453fe8fcc7c0a3fe37e08d0057262fee0'


def verify():
    data = r.inputs()
    schedule = r.blocks(data)
    need(pin(schedule)==SCHEDULE==pin(panel.read(r.HERE/'blocks.json')),'schedule mismatch')
    bank = panel.read(reference.HERE/'rest.json.gz')
    need(pin(bank)==CONTROLS,'different reference')
    doc = reference.report('rest',r.VIEWS,bank)
    need(pin(doc)==CARD==pin(panel.read(reference.HERE/'rest-card.json')),'reference card mismatch')
    tab = reference.card.grid(bank)
    counts = Counter()
    for q,ticket,_ in data:
        key = q['slot'],q['goal'],q['initial']
        need(key in tab and ticket==bank[4*(q['index']//2)]['ticket'],'incorrect branch offset')
        counts[tab[key]['keep']['start']] += 1
    need(counts['ready']==counts['wrong_bin']==318 and sum(counts.values())==len(tab)==640,'wrong hand-backs')
    pairs = doc['opportunities']['pairs']
    for axis,target in [('fixed_goal',(57,57,127)),('fixed_observation',(127,127,126))]:
        for metric,n in zip(('strict','low_impact','witnessed'),target,strict=True):
            p = pairs[axis][metric]
            need(p['must_switch']==n and p['pairs']==320,'different opportunities')
    return dict(schedule=SCHEDULE,blocks=len(schedule['blocks']),positions=len(data),states=dict(counts),
                opportunities=pairs,participant_score=None)


if __name__=='__main__':
    print(json.dumps(verify(),sort_keys=True))
