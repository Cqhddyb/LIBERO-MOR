"""Archive and external-ledger scoring; no new model, physics or sensor calls."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera481 as panel
from camera481 import HERE, FRESH, CONTROL, SUPPORT, base, card, q, digest, need, read, canonical, valid
from fit481 import decisions

ARMS = ('fresh', 'old')
REGISTERED = '58037059072b05895d72aae420228c6729f971c4b13c920fb7778946d7989124'
RELEASE = '933738f0a938dba3d58a26701acad1898353f7d9e6421568232f65954f585adb'


def registered():
    dataset = panel.locked()
    need(digest(dataset[0])==REGISTERED and digest(read(HERE/'release.json'))==RELEASE,
         'unregistered input or authority')
    return dataset


def transitions(x, y):
    need(len(x) == len(y) and all(type(v) is bool for v in x+y), 'non-paired transition')
    return dict(n=len(x), both=sum(a and b for a,b in zip(x,y)), lost=sum(a and not b for a,b in zip(x,y)),
                gained=sum(not a and b for a,b in zip(x,y)), neither=sum(not a and not b for a,b in zip(x,y)))


def counts(points, actions):
    need(len(points) == len(actions) == 32 and all(type(x) is bool for x in actions), 'missing action')
    correct = [x != p['progress']['reached'] for x,p in zip(actions,points)]
    results = dict(n=32, patches=sum(actions), progress_correct=sum(correct),
                   action_changed_across_doses=sum(a != b for a,b in zip(actions[::2],actions[1::2])))
    for k in base.OUTCOMES:
        outcomes = [card.decision(*(s[k] for s in p['branches']),a) for p,a in zip(points, actions)]
        hits = [o['chosen'] for o in outcomes]
        results[k] = dict(hits=sum(hits), rescue=sum(o['rescue'] for o in outcomes),
                          harm=sum(o['harm'] for o in outcomes),
                          could_rescue=sum(o['yes'] and not o['no'] for o in outcomes),
                          at_risk=sum(o['no'] and not o['yes'] for o in outcomes),
                          by_dose=[sum(hits[i::2]) for i in (0,1)],
                          requests_both=sum(all(hits[i:i+2]) for i in range(0,32,2)),
                          starts_all=sum(all(hits[i:i+8]) for i in range(0,32,8)))
    return results


def sensitivity(points, actions):
    by_arm = {k:counts(points,actions[k]) for k in ARMS}
    fresh, old = (actions[k] for k in ARMS)
    change = transitions(fresh,old)
    diff = dict(patch_added=change['gained'],patch_removed=change['lost'],
                progress=transitions(*[[a != p['progress']['reached'] for a,p in zip(actions[k],points)]
                                       for k in ARMS]))
    for criterion in base.OUTCOMES:
        diff[criterion] = transitions(*[[p['branches'][int(a)][criterion] for p,a in zip(points,actions[k])]
                                        for k in ARMS])
    return dict(**by_arm, old_vs_fresh=diff)


def evaluate(points, answers):
    """Only point × polarity is a join key; lexical ordering differs between sessions."""
    by_view = {}
    actions = {name:{} for name in base.POLARITY.values()}
    for arm in ARMS:
        _, rows = base.evaluate(points,answers[arm])
        for name in actions:
            actions[name][arm] = [r[name]['patch'] for r in rows]
        agree = [a==b for a,b in zip(*(actions[name][arm] for name in actions))]
        both = [ok and r['at_least']['correct'] for ok,r in zip(agree,rows)]
        waits = sorted(x['wait_ns'] for x in answers[arm].values())
        by_view[arm] = dict(consistent_actions=sum(agree), both_correct=sum(both),
                            requests_all=sum(all(both[i:i+2]) for i in range(0,32,2)),
                            starts_all=sum(all(both[i:i+8]) for i in range(0,32,8)),
                            calls=len(waits),roundtrip_ns=sum(waits),p50_ns=waits[31],p95_ns=waits[60],
                            generated_ns=sum(x['ns'] for x in answers[arm].values()),
                            within_350ms=sum(card.timely(t) for t in waits))
    return dict(by_view=by_view, **{k:sensitivity(points,v) for k,v in actions.items()})


def check_views(jobs):
    """Only the injected case bypasses the pre-policy guard. Two wordings share each view."""
    baseline = {(j['pair'],j['positive']):j for j in panel.controls()[1]}
    views = {}
    rejected = set()
    for j in jobs:
        key = j['pair'],j['positive']
        fresh = baseline.pop(key)
        need(panel.intervene(fresh)==j, 'changed something besides front age')
        episode = digest([SUPPORT,j['pair']])
        refs = fresh['images']
        need(views.setdefault(j['pair'],refs) == refs,'not the same images for both wordings')
        panel.audit_packet(episode,refs,refs,(0,1,2))
        try:
            panel.audit_packet(episode,refs,j['images'],(0,0,2))
        except ValueError as e:
            need(str(e)=='wrong tick', 'not an isolated stale view')
            rejected.add(key)
    need(not baseline and len(rejected) == 64 and len(views)==32, 'missing pair or stale packet passed')
    passed = len(views)
    refused = len({n for n,_ in rejected})
    return [views[n] for n in range(32)], dict(fresh_pass=passed, old_rejected=refused, guarded_old_score=None)


def external(ledger, actor, seal):
    """Regrade a new actor only on a complete, separately bound pair of runs."""
    need(valid(actor) and actor != q.ACTOR and digest(ledger)==seal and
         set(ledger)=={'actor','support','fresh','old'} and ledger['actor']==actor and
         ledger['support']==SUPPORT, 'bad actor, seal or physical table')
    cfg, old_jobs, points, _ = registered()
    fresh_cfg, fresh_jobs, _, _ = panel.controls()
    check_views(old_jobs)
    responses = {}
    for name,plan,jobs in [('fresh',fresh_cfg,fresh_jobs), ('old',cfg,old_jobs)]:
        data = ledger[name]
        need(set(data)=={'questions','answers'} and data['questions']==digest(plan) and
             type(data['answers']) is list and len(data['answers']) == 64, 'wrong or incomplete panel')
        replies = {}
        for turn, reg, job in zip(data['answers'], plan['registration'], jobs, strict=True):
            need(set(turn) == {'header','packet','value','ns','wait_ns'} and type(turn['value']) is bool
                 and turn['header']==reg['header']==job['header'] and turn['packet']==reg['packet'],
                 'reordered or replaced observation')
            replies[job['pair'],job['positive']] = turn
        responses[name] = replies
    return dict(panel='camera-age', actor=actor, input=seal, support=SUPPORT, certified=False,
                online_score=None, model=evaluate(points,responses))


def example():
    cfg,jobs,points,original = registered()
    views, guard_stats = check_views(jobs)
    measured = read(HERE/'readings.json')
    turns = read(HERE/'turns.json')
    release = read(HERE/'release.json')
    need(release['questions'] == digest(cfg) and release['old'] == FRESH and release['physical']==SUPPORT
         and release['control']==CONTROL and release['actor']==q.ACTOR and release['gate']==q.GATE and
         release['count']==len(turns)==64, 'release drift')
    answers = dict(fresh=original,old=q.check_answers(cfg,jobs,turns))
    tool, fits = decisions(views,points,measured)
    baseline = [r['branches'][0]['strict'] for r in points]
    return dict(panel='camera-age',actor=q.ACTOR, support=SUPPORT, control=CONTROL,
                release=digest(release), answers=digest(turns), readings=digest(measured),
                requests=16, starts=4, handoffs=32, stale_ticks=21, hz=20,
                time='offline matched branch lookup', online_score=None, certified=False,
                guard=guard_stats,
                continue_strict=sum(baseline), model=evaluate(points,answers),
                tool=dict(fits=fits,unique_inputs=len(measured),**sensitivity(points,tool)))


def text_card(report):
    lines = ['Camera age | 4 starts, 16 instructions, 32 handoffs; 21-tick-old front, current wrist.',
             'Offline lookup on 64 previously executed branches. No control or deployment score.']
    def line(label, stats):
        x,y = (stats[k] for k in ARMS)
        d = stats['old_vs_fresh']
        return (f"{label}: strict {x['strict']['hits']}/32 -> {y['strict']['hits']}/32; "
                f"patches {x['patches']} -> {y['patches']}; actions changed "
                f"{d['patch_added']+d['patch_removed']}/32; lost {d['strict']['lost']}, gained {d['strict']['gained']}.")
    for name in base.POLARITY.values():
        lines.append(line(name,report['model'][name]))
    for k, m in report['model']['by_view'].items():
        lines.append(f"{k}: consistent actions across wordings {m['consistent_actions']}/32; "
                     f"round trips within 350 ms {m['within_350ms']}/64.")
    if 'tool' in report:
        lines.extend([line('RGB control (held-start calibration)',report['tool']),
                      f"Capture guard: accepted {report['guard']['fresh_pass']}/32 fresh, refused "
                      f"{report['guard']['old_rejected']}/32 stale. Refusal is not a failed action."])
    return '\n'.join(lines)
