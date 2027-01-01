"""Compare two sealed submissions, not inferred counterfactual trajectories. Standard library only."""
import argparse
from collections import Counter
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_lift as lift
import vla_diag_rua_carry as carry
from vla_diag_rua_load_window import EXAMPLES
from vla_diag_pair_host import canonical, digest, read, save, need

HOSTS = {lift.VERSION:lift, carry.VERSION:carry}
OUTCOMES = ('strict','tolerant','nominal20')


def first(a, b, field):
    return next((i for i,(x,y) in enumerate(zip(a,b,strict=True)) if x[field]!=y[field]),None)


def switched(blocks, k):
    return k>0 and blocks[k-1]['writer']=='skill' and blocks[k]['writer']=='direct'


def divergence(one, two, h, role):
    """Block offsets are zero based, like host 'at'. Post-tick differences are one based."""
    a,b = [u['trace'] for u in (one,two)]
    x,y = a['blocks'],b['blocks']
    left,right = one['blocks'],two['blocks']
    s,t = one['record']['signals'],two['record']['signals']
    need(one['first']['observed']==two['first']['observed'] and len(x)==len(y)==len(left)==len(right)==280//h,
         'different screens or incomplete blocks')
    for l,r in zip(left,right,strict=True):
        need((l['applied']==r['applied']) == (l['axes']==r['axes'] and l['grip']==r['grip']),
             'inconsistent channel commitments')
    idx = {k:first(x,y,k) for k in ('writer','packet','applied')}
    idx.update({k:first(left,right,k) for k in ('axes','grip','state','contacts')})
    for blocks,whole in [('applied','commands'),('state','states'),('contacts','raw')]:
        need((idx[blocks] is None)==(a[whole]==b[whole]),'block and episode commitments disagree')
    offsets = {name:None if value is None else h*value for name,value in idx.items()}
    tick = next((n for n,(l,r) in enumerate(zip(s,t,strict=True),1) if l!=r),None)
    k = idx['applied']
    change = None
    if k is not None:
        # The input at this boundary belongs to the prefix. Motion inside this block does not.
        before = (idx['packet'] is None or idx['packet']>k) and (tick is None or tick>k*h) and all(
            idx[name] is None or idx[name]>=k for name in ('state','contacts'))
        owners = [switched(row,k) for row in (x,y)]
        loaded = [lift.load(row[k*h-1],role//2) for row in (s,t)] if k else None
        change = dict(at=k*h,shared_prefix=before, axes=idx['axes']==k,grip=idx['grip']==k,
                      on_switch=owners,held_before=loaded,
                      loaded_switch=bool(before and any(owners) and loaded and all(loaded)))
    same = tick is None and all(v is None for name,v in idx.items() if name!='writer')
    return dict(first_block_at=offsets,first_signal_tick=tick,change=change,same_except_authority_and_time=same)


def aggregate(rows):
    changes = [r['change'] for r in rows if r['change'] is not None]
    paired = [r for r in changes if r['shared_prefix']]
    switches = [r for r in paired if any(r['on_switch'])]
    result = dict(requests=len(rows),same_except_authority_and_time=sum(r['same_except_authority_and_time'] for r in rows),
                  authority_differs=sum(r['first_block_at']['writer'] is not None for r in rows),
                  changed_commands=len(changes),matched_changes=len(paired),unmatched_changes=len(changes)-len(paired),
                  first_change_on_switch=len(switches),first_change_on_loaded_switch=sum(c['loaded_switch'] for c in switches),
                  first_change_channel=dict(Counter('both' if c['axes'] and c['grip'] else 'axes' if c['axes'] else 'grip'
                                                    for c in paired)),outcomes={})
    for k in OUTCOMES:
        cells = Counter(tuple(r[k]) for r in rows)
        result['outcomes'][k] = dict(both=cells[True,True],left_only=cells[True,False],right_only=cells[False,True],
                                     neither=cells[False,False])
    return result


def compare(left,right):
    """Each argument: (plan, externally saved plan digest, evidence, externally saved evidence digest)."""
    a,pa,u,sa=left
    b,pb,v,sb=right
    protocol=a['protocol']
    need(protocol==b['protocol'] and protocol in HOSTS and pa!=pb and sa!=sb and a['ids']==b['ids'] and
         a['actor']['chunk']==b['actor']['chunk'] and a['catalog']==b['catalog'], 'not independent matched runs')
    host = HOSTS[protocol]
    cat = host.catalog()
    refs = [host.verify(cat,*side) for side in (left,right)]
    need(not {j['key'] for j in a['jobs']}&{j['key'] for j in b['jobs']}, 'shared attempt')
    rows=[]
    for j,l,x,y,g,h in zip(a['jobs'],b['jobs'],u['units'],v['units'],refs[0]['rows'],refs[1]['rows'],strict=True):
        need({k:w for k,w in j.items() if k!='key'}=={k:w for k,w in l.items() if k!='key'}, 'mismatched request')
        r = divergence(x,y,a['actor']['chunk'],j['role'])
        r.update(request=j['request'],group=j['quartet'],role=j['role'],
                 **{k:[g['grade'][k],h['grade'][k]] for k in OUTCOMES})
        rows.append(r)
    return dict(version='paired-carry-or-lift-v1',protocol=protocol,clock='lockstep',certified=False,
                plans=[pa,pb],seals=[sa,sb],reports=[digest(r) for r in refs],same_config=a['actor']['config']==b['actor']['config'],
                transport=[dict(r['transport'],loaded_takeovers=r['card']['loaded_takeovers']) for r in refs],
                summary=aggregate(rows),rows=rows)


def archive(number):
    folder,registration,report=EXAMPLES[number]
    base = SCRIPTS.parent/'experiments/shared'/folder
    reg,doc=read(base/'release.json'),read(base/'report.json')
    need(digest(reg)==registration==doc['release'] and digest(doc)==report, 'source changed')
    return {mode:(p,digest(p),lift.ref.ref.read(base/(mode+'.json.gz')),
                  doc['seals'][mode] if number=='439' else doc['routes'][mode]['seal'])
            for mode,p in reg['plans'].items()}


def example():
    a,b=archive('439'),archive('441')
    return {'439-direct-vs-hybrid':compare(a['direct'],a['hybrid']),
            '439-hybrid-vs-fault':compare(a['hybrid'],a['fault']),
            '441-keep-vs-open':compare(b['keep'],b['open'])}


def load(args):
    p,pin,e,seal=args
    raw=Path(e)
    return read(Path(p)),pin,lift.ref.ref.read(raw) if raw.suffix=='.gz' else read(raw),seal


def line(title, report):
    s=report['summary']
    n=s['first_change_on_switch']
    held=f"{s['first_change_on_loaded_switch']}/{n}" if n else 'n/a'
    offsets=Counter(r['change']['at'] for r in report['rows'] if r['change'] and r['change']['shared_prefix'])
    cameras=' vs '.join(f"{t['reads']}/{t['captures']}/{t['hits']}" for t in report['transport'])
    return (f"{title}: {s['requests']} matched requests; writer differs {s['authority_differs']}; "
            f"equal inputs, delivery and physics {s['same_except_authority_and_time']}; "
            f"changed commands {s['changed_commands']} ({s['matched_changes']} with matched prefix).\n"
            f"First matched change by block start: {dict(offsets)}; channel: {s['first_change_channel']}. "
            f"Loaded / changed on switch: {held}.\nRGB requests/renders/reuses: {cameras}. Strict: {s['outcomes']['strict']}")


def configure(cli):
    cli.add_argument('--example',action='store_true')
    for k in ('left','right'):
        cli.add_argument('--'+k,nargs=4,metavar=('PLAN','PIN','EVIDENCE','SEAL'))
    cli.add_argument('--text',action='store_true')
    cli.add_argument('--out',type=Path)
    cli.add_argument('--expect')


def run(args):
    need((args.example and not args.left and not args.right) or (not args.example and args.left and args.right),
         'give --example or two complete sides')
    obj = example() if args.example else {'submission':compare(load(args.left),load(args.right))}
    need(args.expect is None or args.expect==digest(obj),'unexpected comparison')
    if args.out:save(args.out,obj)
    if args.text:
        print('Lockstep comparisons; no automatic attribution. Do not pool examples.')
        for k,r in obj.items(): print(line(k,r))
        print('report',digest(obj))
    else: print(canonical(obj))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    configure(parser)
    run(parser.parse_args())
