"""Same-tick origin faults. Outcomes are offline branch lookups, never a new rollout."""
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import source505 as src
from source505 import origin, age, peer, digest, need, read, canonical, ARMS

REGISTRY = '9b520af24c93ec1868a0067dcd5e43d3e96bcc713efecbbd1a4ff3e1072c07a5'


def bound(points, headers):
    """In-sample optimum only, for a deterministic function of this input alone."""
    groups = defaultdict(list)
    for p,h in zip(points,headers,strict=True):
        groups[h].append(tuple(b['strict'] for b in p['branches']))
    return dict(distinct=len(groups), conflicting=sum((True,False) in s and (False,True) in s for s in groups.values()),
                maximum=sum(max(map(sum,zip(*s,strict=True))) for s in groups.values()))


def outcomes(points, choices, baseline):
    data = age.counts(points,choices)
    data['actions_changed'] = sum(x!=y for x,y in zip(choices,baseline,strict=True))
    for k in ('strict','tolerant','nominal20'):
        def result(ids):
            return [p['branches'][int(x)][k] for p,x in zip(points,ids,strict=True)]
        data[k]['vs_local'] = age.transitions(result(baseline),result(choices))
    return data


def example():
    # Recheck both original readers before joining the committed input/decision records.
    camera = age.example()
    need(digest(camera)==src.CAMERA and digest(peer.example())==src.ACTORS,'unverified parent')
    points, jobs, views, answers = src.exposures()
    measurements = read(age.HERE/'readings.json')
    need(digest(measurements)==camera['readings'], 'wrong measurements')
    reg = src.registry(views)
    need(digest(reg)==REGISTRY, 'registry changed')
    cards = {}
    for arm in ARMS:
        ledger = src.ledger(views,arm,REGISTRY)
        audit = origin.audit(reg,ledger,REGISTRY)
        # These are experiments on bypassing a rejected input, not scores after rejection.
        selected, headers = defaultdict(list), defaultdict(list)
        for i,r in enumerate(points):
            history, donor, wrist = src.assignment(arm,i)
            need(donor==wrist and r['start']==points[donor]['start'], 'mixed current views or fold')
            pair = [views[history][0],views[donor][1]]
            value = measurements[digest(pair)]
            fold = camera['tool']['fits'][str(r['start'])]
            need(value['frames']==pair and r['start'] not in fold['train'], 'reading or fold identity')
            selected['rgb'].append(not age.panel.rgb.raised(value['value'],fold['cut']))
            for polarity,word in peer.WORDS.items():
                header = jobs[donor,polarity]['header']
                headers[word].append(header)
                for model,table in answers.items():
                    turn = table[donor,polarity]
                    need(turn['header']==header,'reply for wrong question')
                    selected[model+'_'+word].append(age.card.choose(turn['value'],polarity))
        if arm=='local':
            reference = selected
        cards[arm] = dict(guard={k:v for k,v in audit.items() if k not in ('schema','registry_sha256','violations')},
                          ledger=digest(ledger), packet_limit={k:bound(points,v) for k,v in headers.items()},
                          offline={k:outcomes(points,v,reference[k]) for k,v in selected.items()})
    return dict(panel='camera-origin',kind='injected_routing_offline_lookup',certified=False,online_score=None,
                model_calls=0,rollouts=0,registry=REGISTRY,physical=age.SUPPORT,camera=src.CAMERA,actors=src.ACTORS,
                starts=4,requests=16,sites=32,arms=cards)


def text_card(data):
    lines = ['Multi-session camera origins | 4 starts, 16 requests, 32 sites. No new calls or rollouts.',
             'After rejection: offline fault sensitivity only. No valid online score.',
             'Arm: packets rejected /32, wrong-origin slots /96 (same bytes) | RGB strict, lost/gained | packet ceiling']
    for name in ARMS:
        a = data['arms'][name]
        g,s = a['guard'],a['offline']['rgb']['strict']
        lines.append(f"{name}: {g['rejected_packets']}, {g['wrong_origin']} ({g['same_content_wrong_origin']}) | "
                     f"{s['hits']}/32, -{s['vs_local']['lost']}/+{s['vs_local']['gained']} | "
                     f"{a['packet_limit']['at_least']['maximum']}/32")
    for model in ('qwen2b', 'qwen8b'):
        xs = [data['arms'][k]['offline'][model+'_'+word] for k in ARMS for word in peer.WORDS.values()]
        lines.append(f"{model}: strict counts per arm/wording {sorted({x['strict']['hits'] for x in xs})}; "
                     f"maximum decisions changed within wording {max(x['actions_changed'] for x in xs)}/32")
    return '\n'.join(lines)


if __name__=='__main__':
    doc=example()
    reference=HERE/'report.json'
    if sys.argv[1:]==['--new']:
        with reference.open('x',encoding='utf8',newline='\n') as f:
            f.write(canonical(doc)+'\n')
    else:
        need(len(sys.argv)==1 and canonical(doc)==canonical(read(reference)), 'unexpected arguments or report')
    print(text_card(doc))
    print('Canonical SHA-256:',digest(doc))
