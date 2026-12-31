"""Post-hoc joint-success diagnostic for the deterministic open-loop execution probe.

One row per matched request, never a credit for closed-loop repair. Only the
pinned internal example may have a missing replay. External input must pass
the complete execution-card reader first.
"""
import argparse
import csv
import io
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_execution_card as card
import vla_diag_rua_motion_factorial as factorial
from vla_diag_rua_execution_card import MODES, encode, need, pin

PARENT = '50d7e9d51e127b11ee3197400309824b2f3fb576d0c56e92d648933805cfef11'


def single(values):
    need(len(values)==4 and sum(v is None for v in values)<=1,'one matched quartet required')
    for mode,v in zip(MODES,values):
        if v is not None:
            need(v['mode']==mode and type(v['strict']) is type(v['touched']) is bool and
                 type(v['signed_um']) is int and (not v['strict'] or
                 (v['touched'] and abs(v['signed_um'])<=20000)),'inconsistent diagnostic input')
    signature = ''.join('?' if v is None else str(int(v['strict'])) for v in values)
    possible = sorted({signature.replace('?',b) for b in '01'})
    for s in possible:
        kind = factorial.pattern([x=='1' for x in s])
        need((kind=='cancel_both')==(s in ('1001','0110')),'incompatible factorial convention')
    # True/false only for a measured 1001; a missing value or unrelated trial is not a negative.
    opposing = None
    if signature=='1001':
        left,right = values[1:3]
        e1,e2 = sorted([left['signed_um'],right['signed_um']])
        opposing = left['touched'] and right['touched'] and e1 < -20000 and e2 > 20000
    return dict(signature=signature,possible=possible,opposing_errors=opposing,
                **{m+'_um':v['signed_um'] if v is not None else None for m,v in zip(MODES,values)})


def counts(rows):
    def bounds(sig):
        return [sum(r['signature']==sig for r in rows),sum(sig in r['possible'] for r in rows)]
    return dict(n=len(rows),incomplete=sum('?' in r['signature'] for r in rows),
                observed_opposing=sum(r['opposing_errors'] is True for r in rows),
                signatures={s:bounds(s) for s in factorial.SIGNATURES})


def summarize(requests,source):
    keys = [(r['index'],r['role']) for r in requests]
    need(keys and keys==[(i,j) for i in sorted({i for i,_ in keys}) for j in (0,1)],'incomplete or reordered roles')
    fields = ('index','role','target','surface','pair','direction')
    rows = [dict(**{k:r[k] for k in fields},**single(r['values'])) for r in requests]
    groups = {key:{str(t):counts([r for r in rows if r[key]==t]) for t in sorted({r[key] for r in rows})}
              for key in ('pair','surface','direction')}
    result = dict(schema='open-loop-strict-patterns-v1',source=source,order=list(MODES),rows=pin(rows),
                  recovery_credit=None,overall=counts(rows),by=groups)
    return result,rows


def example():
    sys.path.insert(0,str(card.SHARED/'codex-372-rua-frame-transfer'))
    import bounds372 as partial
    parent,episodes = partial.compute()
    need(pin(parent)==PARENT,'changed partial evidence')
    requests = []
    for n in range(0,len(episodes),4):
        four = episodes[n:n+4]
        need(tuple(r['mode'] for r in four)==MODES and len({(r['index'],r['role']) for r in four})==1,
             'misaligned intervention')
        requests.append(dict(four[0],values=[r['values'] for r in four]))
    return summarize(requests,PARENT)


def table(rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    for r in rows:
        writer.writerow(dict(r,possible='|'.join(r['possible'])))
    return stream.getvalue().encode('ascii')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example',action='store_true')
    mode.add_argument('--ledger',type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    dest = cli.add_mutually_exclusive_group(required=True)
    dest.add_argument('--out',type=Path)
    dest.add_argument('--verify',type=Path)
    args = cli.parse_args()
    if args.example:
        need(args.plan is args.seal is None,'do not mix examples and external projections')
        summary,rows = example()
    else:
        need(card.valid(args.plan) and card.valid(args.seal),'independent pins required')
        parent,requests = card.report(card.external(args.ledger),args.plan,args.seal)
        summary,rows = summarize(requests,pin(parent))
    files = {'signatures.json':encode(summary)+b'\n','requests.csv':table(rows)}
    if args.out:
        args.out.mkdir(exist_ok=False)
        for name,data in files.items():
            with (args.out/name).open('xb') as out:
                out.write(data)
    else:
        need({p.name for p in args.verify.iterdir()}==set(files),'unexpected file set')
        for name,data in files.items():
            need((args.verify/name).read_bytes().replace(b'\r\n',b'\n')==data,'changed '+name)
    print(pin(summary),summary['overall'])


if __name__=='__main__':
    main()
