"""Paired lockstep cost. Signed differences are right minus left, never a simulated Pace run."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_matched_delivery as match
from vla_diag_pair_host import canonical, digest, need, read, save

SCHEMA = 'rua-paired-delivery-cost-v1'
STEP = 50_000_000
STAGES = ('camera_ns','upper_ns','skill_ns','other_ns')
KEYS = (*STAGES,'wall_ns','sim_ns','wait_ns','wall_minus_sim_ns','replay_ns',
        'reads','captures','hits','blocks','delegated','returned','actionable','switch_to_direct')
COHORT = '73ea4d6bcf14912183a09f8237cb6b8cb41974148fe023aef9f972b0f8d39781'


def distribution(values):
    seq = sorted(values)
    need(all(type(x) is int and x>0 for x in seq),'invalid call duration')
    n = len(seq)
    def rank(percent):
        return seq[(n*percent-1)//100] if n else None
    return dict(n=n,sum_ns=sum(seq),p50_ns=rank(50),p95_ns=rank(95),over_50ms=sum(x>STEP for x in seq))


def account(u):
    """Only after the native host has checked the unit, grants and replay."""
    tr,r = u['trace'],u['record']
    cam = tr['camera']
    samples = []
    previous = None
    for b in tr['blocks']:
        worker = b['writer']
        after = previous=='skill'
        samples.append((worker,after,b['upper_ns'],b['skill_ns']))
        previous = worker
    upper = sum(x[2] for x in samples)
    skill = sum(x[3] for x in samples)
    delegations = sum(x[0]=='skill' for x in samples)
    rest = r['wall_ns']-cam['ns']-upper-skill
    need(rest>0 and r['wait_ns']==upper+skill and cam['requests']==cam['captures']+cam['hits'] and
         len(tr['grants'])==delegations,'missing time or mismatched receipts')
    sim = r['sim_us']*1000
    books = dict(camera_ns=cam['ns'],upper_ns=upper,skill_ns=skill,other_ns=rest,wall_ns=r['wall_ns'],
                 sim_ns=sim,wait_ns=r['wait_ns'],wall_minus_sim_ns=r['wall_ns']-sim,replay_ns=tr['replay_ns'],
                 reads=cam['requests'],captures=cam['captures'],hits=cam['hits'],blocks=len(samples),
                 delegated=delegations,returned=len(tr['grants']),actionable=sum(x[1] for x in samples),
                 switch_to_direct=sum(a and w=='direct' for w,a,_,_ in samples))
    return books,samples


def contrast(a,b):
    delta = {k:b[k]-a[k] for k in KEYS}
    need(delta['sim_ns']==0 and delta['wall_ns']==sum(delta[k] for k in STAGES) and
         delta['wall_minus_sim_ns']==delta['wall_ns'] and delta['wait_ns']==delta['upper_ns']+delta['skill_ns'],
         'clock decomposition disagrees')
    product = delta['wait_ns']*delta['wall_ns']
    return dict(delta=delta,direction='opposite' if product<0 else 'same' if product>0 else 'tie')


def side(rows):
    items = [x for _,seq in rows for x in seq]
    total = {k:sum(a[k] for a,_ in rows) for k in KEYS}
    post = [(w,t+s) for w,after,t,s in items if after]
    waits = dict(all=distribution(t+s for _,_,t,s in items),upper=distribution(t for _,_,t,_ in items),
                 skill=distribution(s for w,_,_,s in items if w=='skill'),
                 after_return=distribution(t for _,t in post),
                 to_direct=distribution(t for w,t in post if w=='direct'),
                 redelegate=distribution(t for w,t in post if w=='skill'))
    need(waits['after_return']['n']==total['actionable'] and waits['to_direct']['n']==total['switch_to_direct'] and
         waits['all']['sum_ns']==total['wait_ns'] and waits['skill']['n']==total['delegated'] and
         waits['to_direct']['sum_ns']+waits['redelegate']['sum_ns']==waits['after_return']['sum_ns'],
         'post-return denominator or cost drift')
    return dict(total=total,calls=waits)


def panel(entries):
    totals = [side([row[j] for row in entries]) for j in (1,2)]
    counts = Counter(row[0]['direction'] for row in entries)
    return dict(n=len(entries),left=totals[0],right=totals[1],
                **contrast(*(v['total'] for v in totals)),
                per_pair={k:counts[k] for k in ('same','opposite','tie')},
                right_shorter_wall_longer_wait=sum(r['delta']['wall_ns']<0<r['delta']['wait_ns'] for r,_,_ in entries),
                right_longer_wall_shorter_wait=sum(r['delta']['wall_ns']>0>r['delta']['wait_ns'] for r,_,_ in entries))


def group(entries):
    need(entries,'no comparable requests')
    same = [row for row in entries if row[0]['same_path']]
    return dict(all_pairs=panel(entries),same_path=panel(same) if same else None,
                rows=[row[0] for row in entries])


def evaluate(left,right):
    verified = match.compare(left,right)
    entries = []
    for row,l,r in zip(verified['rows'],left[2]['units'],right[2]['units'],strict=True):
        a,b = account(l),account(r)
        same = row['same_except_authority_and_time']
        need(not same or all(x==y for x,y in (row[k] for k in match.OUTCOMES)),'different grades for identical path')
        info = dict(request=row['request'],group=row['group'],role=row['role'],same_path=same,
                    authority_changed=row['first_block_at']['writer'] is not None,
                    left=a[0],right=b[0],**contrast(a[0],b[0]))
        entries.append((info,a,b))
    doc = group(entries)
    for k,t in zip(('left','right'),verified['transport'],strict=True):
        need(doc['all_pairs'][k]['total']=={f:t[f] for f in KEYS},'transport totals differ')
    return dict(delivery=digest(verified),protocol=verified['protocol'],same_config=verified['same_config'],
                plans=verified['plans'],seals=verified['seals'],outcomes=verified['summary']['outcomes'],**doc),entries


def controls():
    root = match.SCRIPTS.parent/'experiments/shared/codex-478-rua-crossed-carry'
    summary = read(root/'rest.summary.json')
    need(digest(summary)==COHORT,'changed physical controls')
    for phase,seal in zip(('pilot','rest'),summary['phases'],strict=True):
        reg = read(root/(phase+'.release.json'))
        proof = read(root/(phase+'.proof.json'))
        need(digest(proof)==seal and proof['release']==digest(reg),'changed matched phase')
        arms = []
        for route in ('direct','hybrid'):
            plan = reg['plans'][route]
            arms.append((plan,digest(plan),match.carry.ref.ref.read(root/f'{phase}.{route}.json.gz'),proof['seals'][route]))
        yield phase,reg['order'],arms


def example():
    stages,combined = {},[]
    for phase,order,arms in controls():
        out,rows = evaluate(*arms)
        need(out['same_config'] and len(rows)==8 and all(r['same_path'] and r['authority_changed'] for r,_,_ in rows),
             'changed transmission panel')
        stages[phase] = dict(order=order,**out)
        combined.extend(rows)
    need(len({(r['group'],r['role']) for r,_,_ in combined})==16,'overlapping phases')
    bank = match.archive('441')
    different,_ = evaluate(bank['keep'],bank['open'])
    need(different['same_path'] is None,'not a negative control')
    return dict(carry=dict(phases=stages,pooled_phases=panel(combined)),changed_lift=different)


def report(source):
    return dict(schema=SCHEMA,clock='lockstep',certified=False,pace_success=None,
                notice='Right minus left. Calls include IPC. Camera totals only. Replay excluded from wall.',**source)


def text(doc):
    lines = [doc['notice'],'Lockstep only. No deployment speed estimate or Pace score.']
    def line(label,a):
        if a is None:
            lines.append(label+': no equal-path comparisons')
            return
        d = a['delta']
        seconds = [d[k]/1e9 for k in ('wall_ns','camera_ns','upper_ns','skill_ns','other_ns')]
        lines.append(f"{label} ({a['n']} pairs): wall {seconds[0]:+.6f} s; " +
                     'camera {:+.6f}, upper {:+.6f}, skill {:+.6f}, residual {:+.6f} s'.format(*seconds[1:]))
        lines.append('  wait vs wall: '+str(a['per_pair']))
        for name in ('left','right'):
            t = a[name]['total']
            post = a[name]['calls']['after_return']
            delay = f"{post['p95_ns']/1e6:.3f} ms" if post['n'] else 'n/a'
            lines.append(f"  {name} wall/sim/wait: {t['wall_ns']/1e9:.3f}/{t['sim_ns']/1e9:.3f}/{t['wait_ns']/1e9:.3f} s; "
                         f"RGB requests/captures/hits {t['reads']}/{t['captures']}/{t['hits']}; "
                         f"post-return call chains {post['n']}, p95 {delay}")
    if 'carry' in doc:
        line('478 Direct vs Hybrid, equal paths',doc['carry']['pooled_phases'])
        for name,part in doc['carry']['phases'].items():
            line(name+' (first: '+part['order'][0]+')',part['same_path'])
        line('441 keep vs open',doc['changed_lift']['same_path'])
    else:
        part = doc['submission']
        lines.append('Same configuration digest: '+str(part['same_config'])+'; equality is not authentication.')
        line('All pairs, including any changed paths',part['all_pairs'])
        line('Equal paths only',part['same_path'])
    lines.append('report '+digest(doc))
    return '\n'.join(lines)


def run(args):
    need((args.example and not args.left and not args.right) or (not args.example and args.left and args.right),
         'give --example or two complete sides')
    source = example() if args.example else dict(submission=evaluate(match.load(args.left),match.load(args.right))[0])
    doc = report(source)
    need(args.expect is None or args.expect==digest(doc),'wrong paired clock report')
    if args.out:
        save(args.out,doc)
    print(text(doc) if args.text else canonical(doc))
