"""Read-only independent check: match by committed headers, count by point sets."""
from pathlib import Path
from fractions import Fraction
from statistics import median
from math import ceil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera481 as c
import score481 as s
import audit476
from camera481 import q, digest, need, canonical, read, HERE, CONTROL, SUPPORT


def recount(points, patches):
    universe = set(range(32))
    doses = [set(range(offset,32,2)) for offset in (0,1)]
    def cover(success, width):
        return sum(set(range(i,i+width)) <= success for i in range(0,32,width))
    means = {}
    for kind in ('fresh','old'):
        patch = patches[kind]
        truth = {n for n,p in enumerate(points) if not p['progress']['reached']}
        good = universe - (patch ^ truth)
        def sides(k):
            return {i//2 for i in doses[k] & patch}
        item = dict(n=len(universe),patches=len(patch),progress_correct=len(good),
                    action_changed_across_doses=len(sides(0)^sides(1)))
        means[kind] = dict(progress=good)
        for metric in ('strict','tolerant','nominal20'):
            a,b = [{i for i in universe if points[i]['branches'][j][metric]} for j in range(2)]
            won = (a-patch) | (b&patch)
            means[kind][metric] = won
            item[metric] = dict(hits=len(won),rescue=len(won-a),harm=len(a-won),could_rescue=len(b-a),
                                at_risk=len(a-b),by_dose=[len(d&won) for d in doses],
                                requests_both=cover(won,2),starts_all=cover(won,8))
        means[kind]['item'] = item
    diff = dict(patch_added=len(patches['old']-patches['fresh']),patch_removed=len(patches['fresh']-patches['old']))
    for key in ('strict','tolerant','nominal20','progress'):
        a,b = (means[k][key] for k in ('fresh','old'))
        diff[key] = dict(n=32,both=len(a&b),lost=len(a-b),gained=len(b-a),neither=len(universe-a-b))
    return dict(fresh=means['fresh']['item'],old=means['old']['item'],old_vs_fresh=diff)


def audit(expected):
    # Also run the interval/decimal reconstruction of the original physical support.
    control = audit476.audit(CONTROL)
    need(control['evidence']==SUPPORT,'unexpected physical support')
    points = read(q.HERE/'ledger.json')
    need(digest(points)==control['ledger'],'control projection changed')
    observed = s.example()
    need(digest(observed)==expected and canonical(observed)==canonical(read(HERE/'report.json')),'wrong report')
    plan = read(q.HERE/'plan.json')
    physical = q.bank.parent.ref.read(q.HERE/'physical.json.gz')
    tables = {}
    for kind,folder in [('fresh',q.HERE),('old',HERE)]:
        replies = read(folder/'turns.json')
        tables[kind] = {t['header']:t for t in replies}
        need(len(tables[kind])==len(replies)==64,'nonunique packet')
    values = read(HERE/'readings.json')
    actions = {k:{'fresh':set(),'old':set()} for k in ('at_least','less_than','tool')}
    fresh = []
    for n,row in enumerate(points):
        job = plan['jobs'][2*n]
        text = c.bank.task.generate(job['index'],job['role'])[0]['instruction']
        first,second,wrist = physical['units'][2*n]['views']
        for kind,front in [('fresh',second),('old',first)]:
            m = values[digest([first,front])]
            x = Fraction(1000*m['absolute'],3*256**2) + Fraction(1,2)
            need(m['value']==int(x),'rounding differs')
            if kind=='fresh':
                fresh.append(m['value'])
            else:
                need(x==Fraction(1,2),'repeated front differs')
            for label in ('at_least','less_than'):
                prompt = c.card.prompt(text,label=='at_least')
                head = c.sha(q.src.wire.header(prompt,[first,front,wrist]))
                value = tables[kind].pop(head)['value']
                if (not value if label=='at_least' else value):
                    actions[label][kind].add(n)
    need(not any(tables.values()),'unmatched answers')
    for n,r in enumerate(points):
        train = [i for i,x in enumerate(points) if x['start']!=r['start']]
        centers = [median([Fraction(fresh[i]) for i in train if points[i]['progress']['reached']==label])
                   for label in (True,False)]
        cut = sum(centers)/2
        fold = observed['tool']['fits'][str(r['start'])]
        need(int(cut)==fold['cut'] and fold['ordered']==(centers[0]>centers[1]),'calibration mismatch')
        if fresh[n] <= cut:
            actions['tool']['fresh'].add(n)
        actions['tool']['old'].add(n)
    for label, choices in actions.items():
        section = observed['tool'] if label=='tool' else observed['model'][label]
        for key,m in recount(points,choices).items():
            need(canonical(m)==canonical(section[key]),'decision mismatch: '+label+' '+key)
    for kind,folder in [('fresh',q.HERE),('old',HERE)]:
        row = observed['model']['by_view'][kind]
        a,b = actions['at_least'][kind],actions['less_than'][kind]
        inconsistent = a ^ b
        wrong = inconsistent | (a ^ {n for n,p in enumerate(points) if not p['progress']['reached']})
        need(row['consistent_actions']==32-len(inconsistent) and row['both_correct']==32-len(wrong)
             and row['requests_all']==16-len({i//2 for i in wrong}) and row['starts_all']==4-len({i//8 for i in wrong}),
             'polarity mismatch')
        ts = read(folder/'turns.json')
        waits = sorted(t['wait_ns'] for t in ts)
        need(row['roundtrip_ns']==sum(waits) and row['generated_ns']==sum(t['ns'] for t in ts)
             and row['within_350ms']==sum(t<=350_000_000 for t in waits)
             and all(row['p%d_ns'%k]==waits[ceil(k*len(waits)/100)-1] for k in [50,95]),'clock mismatch')
    return observed


if __name__ == '__main__':
    need(len(sys.argv)==2,'provide canonical report SHA-256')
    print(s.text_card(audit(sys.argv[1])))
    print('Matched independent recount:',sys.argv[1])
