"""Offline entry point in the extracted four-condition RUA kit. No simulator or policy."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import vla_diag_rua_joint_coverage as joint
from vla_diag_rua_endpoint_check import encode, fields, load, pin, require

REFERENCE = {'development':'e2d3e84da6432177349239cfcaf6c9aca967268861da7d1dad760a8b5f871399',
             'transfer':'a45387b8dabb078963e275d6c22ebd391a5dc300cd323b1d80727cc394fde0e0'}


def verify():
    reference = {}
    files = load(HERE/'checksums.json')
    keys = {'joint.py','vla_diag_rua_joint_coverage.py','vla_diag_rua_endpoint_check.py','README.md','example.json'}
    for split in REFERENCE:
        keys.add(split+'.json')
        for subject in ('living','tray'):
            keys.update(f'{subject}-{split}-{kind}.json' for kind in ('plan','records'))
    fields(files,keys)
    for name in keys:
        path = HERE/name
        require(path.is_file() and not path.is_symlink() and sha256(path.read_bytes()).hexdigest()==files[name],
                'changed kit: '+name)
    for split,expected in REFERENCE.items():
        report = load(HERE/(split+'.json'))
        require(pin(report)==expected,'different reference')
        for subject,card in report['panels'].items():
            key = subject+'-'+split
            plan = load(HERE/(key+'-plan.json'))
            records = load(HERE/(key+'-records.json'))
            actual = joint.score(plan,card['plan'],records,card['ledger'])
            require(pin(actual)==pin(card),'reference mismatch')
            strict = actual['profiles']['strict']
            reference[key] = dict(strict=[strict['episodes'],card['trials']],
                                  full_family=[strict['all_four'],card['families']],
                                  both_objects=[strict['both_families'],card['starts']],
                                  strict_and_done_all_four=actual['agreement']['both'])
    return dict(archived=reference,new_calls=0,new_trials=0,external_score=None)


def prepare(spec,out):
    fields(spec,('policy','starts'))
    require(joint.digest(spec['policy']) and type(spec['starts']) is list and spec['starts'],'invalid specification')
    plan = dict(version=joint.VERSION,policy=spec['policy'],horizon=280,starts=[])
    for site in spec['starts']:
        fields(site,('start','initial'))
        a = site['initial']
        require(type(a) is list and len(a)==2 and a[0] in ('ap','ar') and a[1] in ('bp','br'), 'object order')
        requests = []
        for initial in a:
            ids = [pin([joint.VERSION, spec['policy'], site['start'], initial, cell]) for cell in joint.ORDER]
            requests.append(dict(initial=initial,ids=ids))
        plan['starts'].append(dict(start=site['start'],requests=requests))
    commitment = joint.freeze(plan)
    blanks = [dict(trial=t,plan=commitment,policy=plan['policy'],ticks=None,replay=None,prefix140=None,
                   prefix220=None,end=None,selected=None,changed=None,held=None,mask=None,recovery=None,
                   declaration=None) for t in joint.roster(plan).values()]
    out.mkdir()
    for name,doc in [('plan',plan),('blank',blanks)]:
        with (out/(name+'.json')).open('x',encoding='utf8',newline='\n') as fh:
            fh.write(json.dumps(doc,indent=2,sort_keys=True)+'\n')
    return dict(plan=commitment,registered=len(blanks),issued=0,verified=0,score=None)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd',required=True)
    sub.add_parser('verify')
    create = sub.add_parser('prepare')
    create.add_argument('spec',type=Path)
    create.add_argument('output',type=Path)
    for cmd in ('commit','grade'):
        op = sub.add_parser(cmd)
        op.add_argument('plan',type=Path)
        op.add_argument('records',type=Path)
        op.add_argument('--pin',required=True)
        if cmd=='grade':
            op.add_argument('--ledger',required=True)
    args = ap.parse_args()
    report = verify()
    if args.cmd=='prepare':
        report = prepare(load(args.spec),args.output)
    elif args.cmd in ('commit','grade'):
        plan,records = load(args.plan),load(args.records)
        if args.cmd=='commit':
            # Host-side check before publishing a commitment, not an authentication mechanism.
            ledger = pin(records)
            joint.checked(plan,args.pin,records,ledger)
            report = dict(plan=args.pin,ledger=ledger,rows=len(records),score=None)
        else:
            report = joint.score(plan,args.pin,records,args.ledger)
    print(encode(report).decode())


if __name__=='__main__':
    main()
