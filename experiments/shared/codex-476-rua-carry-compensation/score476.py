"""Join decisions to actual, closed pairs only. Standard library; no policy execution."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import queries476 as q
from queries476 import bank, card, digest, need, task, canonical, read, valid, HERE

POLARITY = {True:'at_least', False:'less_than'}
OUTCOMES = ('strict','tolerant','nominal20')


def shared_inputs(plan, groups, doc, questions):
    cfg, ordered = q.prepare(plan,groups,doc)
    need(canonical(cfg) == canonical(questions), 'question set mismatch')
    centers = []
    for n in range(0,len(doc['units']),2):
        spec = plan['jobs'][n]
        g = groups[spec['index']]
        axis = g['screens'][0]['start']['line_um']
        a,b = doc['units'][n:n+2]
        marks = []
        for u in (a,b):
            trace = u['motion']['signals']
            grade = task.score(trace,spec['role'],axis)
            need(grade == bank.second.judge(trace,spec['role'],axis), 'interval judge mismatch')
            marks.append({k:grade[k] for k in (*OUTCOMES, 'longest_dwell','high_loss_ticks','outside_ticks',
                                                'lost_after_done','peak_um','forward_um')})
        state = card.progress(a['motion']['signals'],spec['role'],axis)
        centers.append(dict(start=spec['index'],role=spec['role'],lost=spec['lost'],progress=state,
                            branches=marks, physical_difference=a['motion']['states'] != b['motion']['states']))
    return ordered, centers


def summarize(entries, label):
    choices = [row[label] for row in entries]
    n = len(choices)
    answer = dict(n=n,patches=sum(c['patch'] for c in choices),
                  progress_correct=sum(c['correct'] for c in choices),
                  generated_in_time=sum(card.timely(c['ns']) for c in choices),
                  roundtrip_in_time=sum(card.timely(c['wait_ns']) for c in choices),
                  generation_ns=sum(c['ns'] for c in choices),roundtrip_ns=sum(c['wait_ns'] for c in choices),
                  least_wait_ns=min(c['wait_ns'] for c in choices),most_wait_ns=max(c['wait_ns'] for c in choices))
    for k in OUTCOMES:
        grades = [card.decision(*(b[k] for b in r['branches']),c['patch']) for r,c in zip(entries,choices,strict=True)]
        counts = {name:sum(g[name] for g in grades) for name in grades[0]}
        counts.update(patch_only=counts['yes']-counts['both'], no_patch_only=counts['no']-counts['both'],
                      measured_threshold=sum(r['branches'][int(not r['progress']['reached'])][k] for r in entries),
                      chosen_on_informative=counts['chosen']-counts['both'])
        need(counts['chosen']-counts['no'] == counts['rescue']-counts['harm'] and
             counts['both']+counts['neither']+counts['informative'] == n, 'inconsistent decomposition')
        answer[k] = counts
    return answer


def evaluate(centers, responses):
    """Each point appears once in the physical denominator, not once per wording."""
    expected = [(i,j,l) for i in (1,6,8,15) for j in range(4) for l in card.LOSSES]
    need([(r['start'],r['role'],r['lost']) for r in centers] == expected and
         set(responses) == {(n,v) for n in range(32) for v in POLARITY}, 'missing, shuffled or extra observation')
    cases = []
    for n,r in enumerate(centers):
        record = dict(r)
        for positive,name in POLARITY.items():
            reply = responses[n,positive]
            gen,wait = reply['ns'],reply['wait_ns']
            need(type(gen) is type(wait) is int and 0 < gen <= wait < task.WALL_NS, 'invalid clock')
            patch = card.choose(reply['value'],positive)
            record[name] = dict(patch=patch, correct=(not patch) == r['progress']['reached'],ns=gen,wait_ns=wait)
        cases.append(record)
    out = {}
    for name in POLARITY.values():
        stats = summarize(cases,name)
        stats['by_missing_ticks'] = {str(d):summarize([x for x in cases if x['lost']==d],name) for d in card.LOSSES}
        for key, batch in [('instructions',2),('starts',8)]:
            batches = [cases[b:b+batch] for b in range(0,len(cases),batch)]
            stats[key] = dict(n=len(batches), all_progress_correct=sum(all(r[name]['correct'] for r in g) for g in batches),
                              all_strict=sum(all(r['branches'][int(r[name]['patch'])]['strict'] for r in g) for g in batches))
        out[name] = stats
    distinct = [x for x in cases if x['progress']['reached']]
    doses = [cases[k:k+2] for k in range(0,len(cases),2)]
    return dict(physical_points=32,starts=4,requests=16,executions=64,answers=64,
                at_threshold=len(distinct),different_motion=sum(r['physical_difference'] for r in cases),
                wording_action_flips=sum(r['at_least']['patch'] != r['less_than']['patch'] for r in cases),
                dose_flips_truth=sum(a['progress']['reached'] != b['progress']['reached'] for a,b in doses),
                dose_flips_action={label:sum(a[label]['patch'] != b[label]['patch'] for a,b in doses)
                                   for label in POLARITY.values()},
                by_dose_um={str(d):[f(r['progress']['um'] for r in cases if r['lost']==d) for f in (min,max)]
                            for d in card.LOSSES},
                main='at_least',results=out,ledger=digest(cases)), cases


def example():
    plan = read(HERE/'plan.json')
    groups = bank.original()
    doc = bank.parent.ref.read(HERE/'physical.json.gz')
    cfg = read(HERE/'questions.json')
    ordered, points = shared_inputs(plan,groups,doc,cfg)
    turns = read(HERE/'turns.json')
    verdict,cases = evaluate(points,q.check_answers(cfg,ordered,turns))
    need(read(HERE/'ledger.json') == cases, 'replacement case records')
    return dict(panel='carry-compensation', protocol=card.VERSION, actor=q.ACTOR,
                evidence=digest(doc), questions=digest(cfg), turns=digest(turns), clock='offline-branch-lookup',
                online_score=None,qualification_not_policy=True,certified=False,**verdict)


def external(response, expected_actor, expected_inputs, expected_support):
    """For a trusted host with the original private RGB packets. No substitution of unseen branches."""
    cfg = read(HERE/'questions.json')
    data = bank.parent.ref.read(HERE/'physical.json.gz')
    need(all(valid(k) for k in (expected_actor,expected_inputs,expected_support)) and
         digest(data) == expected_support and digest(cfg) == expected_inputs and
         set(response) == {'questions','actor','answers'} and response['actor'] == expected_actor and
         response['questions'] == expected_inputs, 'wrong submission')
    ordered, points = shared_inputs(read(HERE/'plan.json'),bank.original(),data,cfg)
    replies = {}
    for job,m,a in zip(ordered,cfg['registration'],response['answers'],strict=True):
        need(set(a) == {'header','packet','value','ns','wait_ns'} and a['header'] == job['header'] and
             a['packet'] == m['packet'], 'changed question or images')
        replies[job['pair'],job['positive']] = a
    return dict(actor=expected_actor, input=digest(response), physical=expected_support, online_score=None,
                certified=False, **evaluate(points,replies)[0])


def text_card(report):
    def rate(num, den):
        return f'{num}/{den}' if den else 'n/a'
    lines = ['Qwen3-VL-2B-Instruct | 4 starts, 16 requests, 32 handoffs, 64 physical branches.',
             'Offline visual choice on a known demonstration skill. Not a deployment or autonomous score.']
    for name in POLARITY.values():
        g = report['results'][name]
        s = g['strict']
        lines.append(f"{name}: progress {g['progress_correct']}/32; strict {s['chosen']}/32; "
                     f"no patch {s['no']}/32; always patch {s['yes']}/32; threshold {s['measured_threshold']}/32; "
                     f"upper bound {s['possible']}/32. Rescues {rate(s['rescue'],s['patch_only'])}, "
                     f"harms {rate(s['harm'],s['no_patch_only'])}, roundtrip within 350 ms {g['roundtrip_in_time']}/32.")
    lines.append(f"Changing wording changed the command {report['wording_action_flips']}/32 times.")
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest='command',required=True)
    ex = subs.add_parser('example')
    ex.add_argument('--expect')
    sub = subs.add_parser('score')
    sub.add_argument('file',type=Path)
    for field in ('actor','seal','inputs','support'):
        sub.add_argument('--'+field,required=True)
    args = cli.parse_args()
    if args.command == 'example':
        out = example()
        need(args.expect is None or args.expect == digest(out), 'unexpected result')
        print(text_card(out))
        print('report',digest(out))
    else:
        obj = read(args.file)
        need(digest(obj) == args.seal,'wrong file')
        print(canonical(external(obj,args.actor,args.inputs,args.support)))
