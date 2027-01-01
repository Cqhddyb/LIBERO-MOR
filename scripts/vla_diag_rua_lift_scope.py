"""Stage-specific overlap of source demonstrations with verified Atlas lift requests.

No inference about visual consumption, pretraining, or the rest of a hybrid agent.
The organizer authenticates the source ledger independently, before collecting scores.
"""
import argparse
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_mixed_lift as mixed
from vla_diag_rua_mixed_lift import lift, canonical, digest, need, read, save, valid

VERSION = 'atlas-lift-source-scope-v1'
HOSTS = {lift.VERSION:lift, mixed.VERSION:mixed}
CLASSES = ('same_request','same_start_other_instruction','same_goal_new_start','target_new_height',
           'present_not_target','absent_from_library','unknown')


def index(cat):
    rows = {}
    for s in cat['starts']:
        for q,meaning in zip(s['requests'],s['meanings'],strict=True):
            op,obj,mm = meaning
            need(op=='lift_return' and obj in s['items'] and q not in rows, 'not a unique lift request')
            rows[q] = dict(reset=s['screen']['start']['reset'],room=s['room'],scene=s['items'],target=obj,height=mm)
    return rows


def library(ledger, pin, actor, table):
    if ledger is None:
        need(pin is None, 'ledger missing')
        return False, []
    need(set(ledger)=={'version','actor','stage','evidence','complete','expected','samples'} and digest(ledger)==pin
         and ledger['version']==VERSION and ledger['actor']==digest(actor), 'wrong source scope or participant')
    need(type(ledger['stage']) is str and ledger['stage'].strip()==ledger['stage'] and ledger['stage'] and
         valid(ledger['evidence']) and len(set(ledger['evidence']))>1, 'missing stage or evidence')
    complete, expected = ledger['complete'],ledger['expected']
    need(type(complete) is bool and type(expected) is int and expected>0 and type(ledger['samples']) is list,
         'invalid ledger budget')
    seen, rows, n = set(), [], 0
    for x in ledger['samples']:
        need(set(x)=={'request','count'} and x['request'] in table and x['request'] not in seen and
             type(x['count']) is int and x['count']>0, 'unknown or repeated example; aggregate counts first')
        q = x['request']
        seen.add(q)
        rows.append((q,table[q],x['count']))
        n += x['count']
    need(n <= expected and (not complete or n==expected), 'incomplete or excess stage count')
    return complete,rows


def classify(query, entry, complete, demos):
    def count(f):
        n = sum(c for q,s,c in demos if f(q,s))
        return n if n or complete else None
    hits = dict(request=count(lambda q,s:q==query),start=count(lambda q,s:s['reset']==entry['reset']),
                goal=count(lambda q,s:(s['target'],s['height'])==(entry['target'],entry['height'])),
                target=count(lambda q,s:s['target']==entry['target']),height=count(lambda q,s:s['height']==entry['height']),
                present=count(lambda q,s:entry['target'] in s['scene']),room=count(lambda q,s:s['room']==entry['room']))
    # Presence is evidence even in partial ledgers. Absence requires a complete audited source set.
    if hits['request']:
        bucket = 'same_request'
    elif not complete:
        bucket = 'unknown'
    else:
        bucket = next((name for k,name in zip(('start','goal','target','present'),CLASSES[1:5],strict=True)
                       if hits[k]), 'absent_from_library')
    surface = 'observed' if hits['room'] else ('absent' if complete else 'unknown')
    return dict(group=bucket,surface=surface,source_counts=hits)


def enroll(cat, plan, pin, ledger=None, ledger_pin=None):
    need(plan['protocol'] in HOSTS, 'unsupported protocol')
    HOSTS[plan['protocol']].check_plan(cat,plan,pin)
    table = index(cat)
    complete,demos = library(ledger,ledger_pin,plan['actor'],table)
    rows = []
    for job in plan['jobs']:
        q = job['request']
        rows.append(dict(request=q,key=job['key'],quartet=job['quartet'],role=job['role'],
                         **classify(q,table[q],complete,demos)))
    return dict(version=VERSION,plan=pin,ledger=ledger_pin,actor=digest(plan['actor']),complete=complete,
                stage=None if ledger is None else ledger['stage'],rows=rows)


def counts(rows):
    n = len(rows)
    return dict(requests=n,starts=len({r['quartet'] for r in rows}),
                **{k:sum(r[k] for r in rows) if n else None for k in ('strict','tolerant','nominal20')})


def score(cat, plan, pin, ledger, ledger_pin, assignment, frozen, evidence, seal):
    need(digest(assignment)==frozen and canonical(assignment)==canonical(enroll(cat,plan,pin,ledger,ledger_pin)),
         'post-hoc reassignment')
    physical = HOSTS[plan['protocol']].verify(cat,plan,pin,evidence,seal)
    rows = []
    for a,b in zip(assignment['rows'],physical['rows'],strict=True):
        need((a['quartet'],a['role'])==(b['quartet'],b['role']), 'mismatched outcome')
        rows.append(dict(a,**{k:b['grade'][k] for k in ('strict','tolerant','nominal20')}))
    return dict(version=VERSION,assignment=frozen,seal=seal,stage=assignment['stage'],complete=assignment['complete'],
                scope='source_library_only',model_training_exposure='unknown',total=counts(rows),
                by_overlap={g:counts([r for r in rows if r['group']==g]) for g in CLASSES},
                by_surface={k:counts([r for r in rows if r['surface']==k]) for k in ('observed','absent','unknown')},
                rows=rows)


def examples():
    """Recompute only the three named archived arms. Bind library inputs to verified 438 commands."""
    shared = SCRIPTS.parent/'experiments/shared'
    cat = lift.catalog()
    source = lift.ref.ref.read(lift.ref.HERE/'pilot.json.gz')
    roots = [shared/name for name in ('codex-439-rua-loaded-handback','codex-441-rua-grip-fallback',
                                      'codex-450-rua-mixed-transport')]
    pins = ['48bfa7530bb9897a2ed31fc464bba14b00c1e019572428848b45ec0ba27ca2c9',
            '4d74a4cdd57b67a6965183ae9ef7f12b176c21ecf8367436716e892312a1b75e',
            '8b5b60d995099c916f20a4bfb1ab6e23b2dcb207794621b3d62be73aa60b053e']
    seals = ['83a41460dbcb711584d92b20533288ee0086fade096dd9904387952ed33039d4',
             'f9e5f78b4b255ef056313b37a4f04b1f3ba4d82578e66bfaf7b97a3efb89df43',
             'e9be27978a4fb0a11558f2323c63c85e203a5ff7173df93a6c8ee287a71fc3a7']
    motor = read(roots[0]/'motor.json')
    jobs = {}
    for i,(name,mode,idx) in enumerate((('439-H','hybrid',9),('441-K','keep',14),('450-C','C',14))):
        order = read(roots[i]/'release.json')
        need(digest(order)==pins[i], 'changed source release')
        p = order['plans'][mode]
        src, = [s for s in cat['starts'] if s['index']==idx]
        g, = [g for g in source['groups'] if g['index']==idx]
        tapes = [u['motion']['commands'] for u in g['units'][:4]]
        if i==0:
            need(digest(motor)==order['motor'] and motor['development']==idx and
                 tapes==[r['commands'] for r in motor['motions']] and motor['asset']==p['actor']['config'],
                 'unmatched transferred motor')
        elif i==1:
            need(tapes==order['motor']['inputs'] and order['motor']['asset']==p['actor']['config'], 'wrong gap source')
        else:
            need(order['prior']==pins[1] and order['controls'][mode]['asset']==p['actor']['config'] and
                 tapes==read(roots[1]/'release.json')['motor']['inputs'], 'wrong mixed source')
        book = dict(version=VERSION,actor=digest(p['actor']),stage='fixed-control-source',
                    evidence=digest([pins[i],tapes]),complete=True,expected=4,
                    samples=[dict(request=q,count=1) for q in src['requests']])
        a = enroll(cat,p,digest(p),book,digest(book))
        jobs[name] = (p,book,a,roots[i]/(mode+'.json.gz'),seals[i])
    out = {}
    for name,(p,book,a,path,seal) in jobs.items():
        card = score(cat,p,digest(p),book,digest(book),a,digest(a),lift.ref.ref.read(path),seal)
        out[name] = dict(ledger=book,card=card)
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    ops = cli.add_subparsers(dest='op',required=True)
    ops.add_parser('example')
    for name in ('enroll','score'):
        p = ops.add_parser(name)
        p.add_argument('--plan',type=Path,required=True)
        p.add_argument('--pin',required=True)
        p.add_argument('--ledger',type=Path)
        p.add_argument('--ledger-pin')
        p.add_argument('--out',type=Path,required=True)
        if name=='score':
            p.add_argument('--assignment',type=Path,required=True)
            p.add_argument('--frozen',required=True)
            p.add_argument('--evidence',type=Path,required=True)
            p.add_argument('--seal',required=True)
    a = cli.parse_args()
    if a.op=='example':
        examples_doc = examples()
        for name,x in examples_doc.items():
            card = x['card']
            print(name,card['rows'][0]['group'],card['rows'][0]['surface'],canonical(card['total']))
        print('source library only; model training unknown',digest(examples_doc))
        return
    cat = lift.catalog()
    args = cat,read(a.plan),a.pin,read(a.ledger) if a.ledger else None,a.ledger_pin
    if a.op=='enroll':
        result = enroll(*args)
    else:
        evidence = lift.ref.ref.read(a.evidence) if a.evidence.suffix=='.gz' else read(a.evidence)
        result = score(*args,read(a.assignment),a.frozen,evidence,a.seal)
    save(a.out,result)
    print(digest(result))


if __name__=='__main__':
    main()
