"""Build a visual conflict panel from two fully closed 443 phases. No model or physics entry point."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent/'codex-443-rua-visual-release'
sys.path[:0] = [str(HERE),str(LIVE)]
import cross
import release443 as a
from release443 import GATE, MODEL, need, digest, sha, valid, source, read, save, canonical, peer

HIGH = 'The target is now raised well above its original height.'
LOW = 'The target is now close to its original height.'
CLOSED = '8ce85fbd1d4380865738df8550168cf3e486873f3401ab17da360abdc8b2b28b'


def text(i,j,statement):
    original = a.prompt(i,j)
    old = HIGH if a.ask_high(i,j) else LOW
    need(statement in ('H','L') and original.count(old)==1, 'unexpected statement')
    return original.replace(old, HIGH if statement=='H' else LOW)


def combine(high,low,code):
    need(code in cross.CODES and len(high)==len(low)==3 and high[0]==low[0], 'wrong pairing')
    return [high[0],(high if code[0]=='H' else low)[1],(high if code[1]=='H' else low)[2]]


def bind(frames, key, raw):
    need(key==sha(raw) and len(raw)==a.SIZE and frames.setdefault(key,raw)==raw, 'different private RGB')


def old_inputs(folder):
    # Only reached after full public verification. No re-render or replay.
    from bridge443 import unpack, validate
    seen = a.history()
    frames, calls = {}, {}
    fixture = read(MODEL/'gate.json')
    for phase in a.ORDER:
        doc = a.ref.ref.read(LIVE/(phase+'.json.gz'))
        need(digest(doc)==read(LIVE/(phase+'.seal.json'))['evidence'], 'source changed')
        for label,i,end in a.batches(phase):
            for j,call in enumerate(doc[label]['calls']):
                ident = a.query_key(call['turn'])
                a.register(seen,ident)
                if folder is not None:
                    for mode in a.MODES:
                        box = folder/phase/label/mode/'spool'/str(j)
                        need(validate(box,folder/phase/'issued',i,j,fixture)==call, 'unmatched observation')
                        key, _, rgb, meta = unpack((box/'input').read_bytes(),i,j)
                        need(ident==key and dict(meta,turn=call['turn'])==call, 'original packet drift')
                        for k,raw in zip(meta['images'],rgb,strict=True):
                            bind(frames,k,raw)
                calls[i,j,'H' if end==150 else 'L'] = call
    need(len(calls)==32, 'both phases required')
    return frames,calls,seen


def payload(job, frames):
    images = [frames[k] for k in job['images']]
    need(list(map(sha,images))==job['images'], 'frame mismatch')
    return images


def packet(job, frames):
    return peer.wire.packet(job['text'], payload(job,frames))


def compile_cases(report, calls):
    archived = {}
    unique = {}
    ids = {(r['start'],r['role'],'H' if r['end']==150 else 'L'):r for r in report['rows']}
    panel = dict(version=cross.VERSION, source=digest(report), rows=[])
    for i in a.INDEX:
        for j in range(4):
            old_claim = 'H' if a.ask_high(i,j) else 'L'
            by_pose = {k:calls[i,j,k] for k in 'HL'}
            outcomes = {}
            for k,item in by_pose.items():
                row = ids[i,j,k]
                need(row['images']==item['images'] and row['answer']==item['turn']['value'], 'bad prior')
                for mode in a.MODES:
                    branch = row[mode]
                    outcomes[k+('H' if branch['hold'] else 'L')] = branch['strict']
            keys = {}
            for code in cross.CODES:
                prompt = text(i,j,code[2])
                images = combine(by_pose['H']['images'],by_pose['L']['images'],code)
                header = sha(peer.wire.header(prompt,images))
                keys[code] = header
                if code[0]==code[1] and code[2]==old_claim:
                    old = by_pose[code[0]]['turn']
                    need(old['header']==header and header not in archived, 'bad reused query')
                    archived[header] = old['value']
                else:
                    item = dict(text=prompt,images=images,header=header)
                    need(item == unique.setdefault(header,item), 'header collision')
            panel['rows'].append(dict(start=i,role=j,strict=outcomes,keys=keys))
    need(len(archived)==32 and not (set(archived) & set(unique)) and
         cross.validate(panel)==set(archived)|set(unique), 'old packet requested or missing query')
    return panel, archived, [unique[h] for h in sorted(unique)]


def design(folder=None):
    base = a.design()
    report = a.summarize(a.INDEX,[r for phase in a.ORDER for r in a.check(base,phase)['rows']])
    need(digest(report)==CLOSED, 'unsealed or different source')
    frames,calls,seen = old_inputs(folder)
    panel, archived, jobs = compile_cases(report,calls)
    saved = read(HERE/'plan.json')['registration'] if folder is None else None
    reg = []
    for n,j in enumerate(jobs):
        packet_sha = sha(packet(j,frames)) if folder is not None else saved[n]['packet']
        identity = a.query_key(dict(header=j['header'],packet=packet_sha))
        a.register(seen,identity)
        reg.append(identity)
    spec = dict(source=CLOSED, plan443=digest(base[1]), gate=GATE, medium=peer.SNAPSHOT, protocol=peer.lock(),
                compiler=source(Path(__file__)), scorer=source(Path(cross.__file__)), panel=digest(panel),
                archived=digest(archived), inputs=digest(jobs), registration=reg)
    return spec,(panel,archived),jobs,frames


def locked(folder=None):
    data = design(folder)
    need(canonical(data[0])==canonical(read(HERE/'plan.json')) and
         canonical(data[1][0])==canonical(read(HERE/'panel.json')), 'plan or panel drift')
    return data


def authorize(spec,issuer):
    need(valid(issuer) and 0<len(spec['registration'])<=96, 'invalid release')
    return dict(plan=digest(spec),issuer=issuer,issued=len(spec['registration']))


def measured(spec, prior, jobs, turns):
    fixture = read(MODEL/'gate.json')
    panel,archived = prior
    answers = dict(archived)
    for job,key,turn in zip(jobs,spec['registration'],turns,strict=True):
        v = peer.src.check_turn(turn,job['text'],job['images'],'feedback',fixture)
        need(type(v) is bool and key==a.query_key(turn) and job['header']==key['header'] and
             key['header'] not in answers, 'changed or repeated input')
        answers[key['header']] = v
    actor = digest([peer.SNAPSHOT,peer.lock(),GATE,'stateless-restricted-feedback'])
    ledger = dict(panel=digest(panel),actor=actor,answers=answers)
    result = cross.external(panel,digest(panel),actor,ledger,digest(ledger))
    result.update(plan=digest(spec),turns=digest(turns),new_calls=len(turns),reused=len(archived),
                  generation_ns=a.distribution(t['ns'] for t in turns),roundtrip_ns=a.distribution(t['wait_ns'] for t in turns))
    return ledger,result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_mutually_exclusive_group(required=True)
    actions.add_argument('--freeze',type=Path)
    actions.add_argument('--check',action='store_true')
    actions.add_argument('--release')
    actions.add_argument('--verify',action='store_true')
    args = cli.parse_args()
    if args.freeze:
        plan,previous,_,_ = design(args.freeze)
        save(HERE/'plan.json',plan)
        save(HERE/'panel.json',previous[0])
    spec,previous,jobs,_ = locked()
    print('plan',digest(spec),'panel',spec['panel'],'new',len(jobs))
    if args.release:
        permit = authorize(spec,args.release)
        save(HERE/'release.json',permit)
        print('proposed',digest(permit))
    if args.verify:
        permit = read(HERE/'release.json')
        need(permit==authorize(spec,permit['issuer']), 'changed release')
        ledger,result = measured(spec,previous,jobs,read(HERE/'turns.json'))
        need(canonical(ledger)==canonical(read(HERE/'ledger.json')) and
             canonical(result)==canonical(read(HERE/'summary.json')), 'different result')
        print('summary',digest(result),'seal',digest(ledger), 'actor',ledger['actor'])
        print(canonical({k:v for k,v in result['card'].items() if k!='rows'}))
