"""Verify the full panel, keeping the failed replay and its separate audit visible.

Only the original private host can issue the untouched tail. Never run the
original whole-panel entry again. Public verification needs no private path.
"""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_tape339 as a
from audit_tape339 import m, gate, pin, read, encode, save, require, digest

AUDIT = 'e66a959e0bb496d8ba8ac8474502520dd3876fc6081de28a2d34b26ac33bec1f'


def proof():
    item = read(m.HERE/'motor-audit14.json')
    require(pin(item)==AUDIT and item['audit']==pin(a.contract()) and item['original']==a.SPEC and
            item['key']==a.KEY and item['evidence']==a.PREFIX and item['source']==a.FILES and
            item['earlier_replay']=='rejected_before_tape_read' and item['actor_calls']==0 and
            item['score'] is None, 'not the separately recorded tape audit')
    return item


def check_row(row):
    item = proof()
    require(pin(row)==item['row'] and row['id']==item['trial'] and row['wire']['key']==item['key'] and
            row['start']==item['handover'] and pin(row['online'])==row['replay']==item['replay'] and
            all(sha256(encode(row[k])+b'\n').hexdigest()==a.FILES[v] for k,v in [('wire','wire'),('online','result')]),
            'different trajectory or independent audit')


def suffix(jobs, consumed):
    require(len(jobs)==64 and len(consumed)==14 and consumed==[j['key'] for j in jobs[:14]] and
            len({j['key'] for j in jobs})==64 and jobs[13]['key']==a.KEY and pin(jobs[14:])==a.SUFFIX,
            'reused, reordered or unregistered key')
    return jobs[14:]


def first_batch(root):
    audited,receipt = a.collect(root)
    require(encode(receipt)==encode(proof())==encode(read(a.location(root)/'audit.json')), 'audit not closed')
    check_row(audited)
    rows = [gate.collect(root,j)[1] for j in m.tickets()[:13]]+[audited]
    keys = [r['wire']['key'] for r in rows]
    require(set(keys)=={p.stem for p in root.glob('*.spent')}, 'unknown previous issuance')
    return rows, suffix(m.tickets(), keys)


def scope(rows):
    return dict(schema='motor-original-tail-v1',initial=a.SPEC,first=pin(rows),separate=AUDIT,tail=a.SUFFIX,
                code=digest(Path(__file__)))


def destination(root):
    return root.with_name(root.name+'-tail')


def verify(folder, seal):
    doc = m.read_both(folder)
    check_row(doc['trials'][13])
    report = m.verify(doc,seal)
    require(encode(report)==encode(read(folder/'motor-card.json')), 'incorrect whole card')
    return dict(panel=seal,card=pin(report),original_pairs=13,original_replay_rejections=1,
                supplementary_verifications=1,supplement=AUDIT,untouched_tail_pairs=50,
                online=64,verified_tapes=64,requests=8,participant_score=None)


def publish_private(root, out):
    rows,jobs = first_batch(root)
    require(read(out/'scope.json')==scope(rows) and pin(read(out/'reserved.json'))==a.SPEC and
            {p.name for p in out.iterdir() if p.is_dir()}=={j['id'] for j in jobs} and
            {p.stem for p in out.glob('*.spent')}=={j['key'] for j in jobs}, 'not a full tail')
    for j in jobs:
        require(read(out/j['id']/'issued.json')==j and read(out/j['id']/'closed.json')==dict(key=j['key'],exit=0),
                'missing issued or closed tail pair')
        start,row = gate.collect(out,j)
        m.check_initial(j['request'],start)
        a.inspect_online(out/j['id'],j)
        rows.append(row)
    doc = dict(schema=m.SCHEMA,jobs=pin(m.tickets()),starts=m.START,trials=rows)
    seal = pin(doc)
    report = m.verify(doc,seal)
    for target in '12':
        shard = dict(doc,trials=[r for r in rows if r['id'][0]==target])
        with (out/('motor-'+target+'.json.gz')).open('xb') as f:
            f.write(gzip.compress(encode(shard)+b'\n',mtime=0))
    save(out/'motor-card.json',report)
    require(encode(m.read_both(out))==encode(doc), 'archive mismatch')
    return verify(out,seal)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    for mode in ('check','issue-tail','verify'):
        group.add_argument('--'+mode,type=Path)
    cli.add_argument('--source',type=Path)
    cli.add_argument('--training',type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    if args.verify:
        require(m.valid(args.pin) and not args.source and not args.training, 'need complete public receipts')
        print(encode(verify(args.verify,args.pin)).decode())
        return
    root = (args.check or args.issue_tail).resolve(strict=True)
    out = destination(root)
    require(not out.exists(), 'tail already reserved')
    spec = m.contract()
    rows,jobs = first_batch(root)
    ticket = scope(rows)
    m.live.check_paths(out,dict(jobs=jobs))
    if args.check:
        print(pin(ticket),len(rows),len(jobs))
        if not args.source and not args.training:
            return
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.platform=='win32' and
            sys.version.split()[0]==m.reset.PROFILE['python'] and args.source and args.training,
            'original private profile only')
    source,training = args.source.resolve(strict=True),args.training.resolve(strict=True)
    for who in '12':
        gate.restore(who,source)
    m.q.learner(training)
    if args.check:
        print('original actor inputs verified')
        return
    require(args.pin==pin(ticket), 'unregistered suffix')
    out.mkdir(mode=0o700,exist_ok=False)
    save(out/'scope.json',ticket)
    save(out/'reserved.json',spec)
    for j in jobs:
        require(not (root/(j['key']+'.spent')).exists() and not (root/j['id']).exists(), 'duplication')
        start,row = gate.acquire(out,spec,j,Path(m.__file__).resolve(),source,training)
        m.check_initial(j['request'],start)
        m.inspect(j,row)
        save(out/j['id']/'closed.json',dict(key=j['key'],exit=0))
    summary = publish_private(root,out)
    save(out/'accounting.json',summary)
    print('verified all',summary['panel'],flush=True)


if __name__=='__main__':
    main()
