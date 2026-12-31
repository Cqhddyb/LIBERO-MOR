"""Freeze, execute or independently score the Atlas paired-instruction Hybrid protocol."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
SHARED = ROOT/'experiments/shared'
KIT = SHARED/'codex-402-atlas-instruction-pairs'
BASE = SHARED/'codex-367-atlas-depth-alignment'
ORDER = SHARED/'codex-389-atlas-ordered-alignment'
REFERENCE = SHARED/'codex-398-atlas-reference-choice'
sys.path[:0] = [str(p) for p in (SCRIPTS, KIT, BASE, ORDER, REFERENCE)]
import pairs
from pairs import canonical, digest, need, read, save, valid

VERSION = 'atlas-paired-osc-host-v1'
ARCHIVE = '1c971ee0251940ed9b0808fcbf609be060449008877dcd3d270a55bc14e66dfb'
CATALOG = 'fe6e9fafcca1ad6d26fc50479d8ae3fef2381e950c158e1f945475f093327220'


def sha(data):
    return sha256(data).hexdigest()


def source(path):
    return sha(path.read_bytes().replace(b'\r\n', b'\n'))


def catalog(path):
    raw = path.read_bytes()
    need(sha(raw) == ARCHIVE, 'wrong 402 ZIP')
    # Do not import or extract executable files from an archive.
    with ZipFile(BytesIO(raw)) as z:
        data = z.read('catalog.json')
        need(sha(data) == CATALOG, 'wrong 402 catalog')
        for name in z.namelist():
            if name.endswith('.py'):
                need(sha(z.read(name)) == source((KIT if name == 'pairs.py' else SCRIPTS)/name),
                     'local compiler or judge differs from 402')
    return pairs.validate(json.loads(data))


def host_pin():
    # Host updates must invalidate a release but never mint replacement policy keys.
    pins = read(BASE/'plan.json')['sources']
    files = [ROOT/p for p in pins]
    files.extend([BASE/'plan.json', ORDER/'read389.py', ORDER/'run389.py', REFERENCE/'read398.py',
                  SHARED/'codex-022/bridge_v2.py', KIT/'pairs.py'])
    files.extend(SCRIPTS/f'vla_diag_{name}.py' for name in (
        'pair_host', 'pair_worker', 'pair_runtime', 'atlas_rua', 'rua_hybrid', 'rua_deadline',
        'rua_fixture', 'rua_declaration', 'rua_open_control'))
    actual = {p.relative_to(ROOT).as_posix():source(p) for p in files}
    need(all(actual[k] == v for k,v in pins.items()), 'changed commissioning stack')
    return digest(actual)


def freeze(cat, ids, upper, skill, config, chunk):
    need(valid(upper) and (skill is None or valid(skill)) and valid(config), 'bad actor/configuration hash')
    need(type(chunk) is int and 1 <= chunk <= 20 and 280 % chunk == 0, 'need whole blocks of 1-20 ticks')
    selected = [s['id'] for s in pairs.select(cat, ids)]
    actor = dict(protocol=VERSION, upper=upper, skill=skill, config=config, chunk=chunk)
    reg = pairs.registration(cat, digest(actor), selected)
    return dict(host=host_pin(), archive=ARCHIVE, actor=actor, ids=selected, registration=reg,
                commitment=digest(reg))


def check_plan(cat, plan, pin):
    need(digest(plan) == pin, 'wrong independent plan pin')
    a = plan['actor']
    expected = freeze(cat, plan['ids'], a['upper'], a['skill'], a['config'], a['chunk'])
    need(canonical(plan) == canonical(expected), 'changed configuration/source or roster')


def motion(s, record, facts):
    return dict(key=record['binding']['key'], start=digest(s['screen']['start']), signals=record['signals'],
                sim_us=record['sim_us'], delivered=[b['applied'] for b in facts['blocks']],
                **{k:facts[k] for k in ('commands','raw','states')})


def natural(x):
    return type(x) is int and x >= 0


def audit(s, actor, record, trace):
    need(set(trace) == {'screen','blocks','grants','camera','commands','raw','states','replayed','replay_ns'},
         'missing or extra trace')
    need(trace['screen'] == record['binding']['screen'] and
         all(valid(trace[k]) for k in ('commands','raw','states')) and
         trace['replayed'] == digest(motion(s,record,trace)) and
         natural(trace['replay_ns']) and 0 < trace['replay_ns'] < s['wall_limit_ns'], 'unverified physical replay')
    h = actor['chunk']
    n = s['ticks']//h
    blocks = trace['blocks']
    need(type(blocks) is list and len(blocks) == n, 'missing control interval')
    grants = []
    for k,b in enumerate(blocks):
        need(set(b) == {'at','upper_ns','skill_ns','packet','writer','selected','applied'} and
             natural(b['at']) and b['at'] == k*h and valid(b['packet']) and valid(b['selected']) and
             b['applied'] == b['selected'] and b['writer'] in ('direct','skill') and
             natural(b['upper_ns']) and b['upper_ns'] > 0 and natural(b['skill_ns']), 'invalid dispatch')
        if b['writer'] == 'skill':
            need(actor['skill'] is not None and b['skill_ns'] > 0, 'unauthorized skill')
            end = (k+1)*h
            grants.append(dict(start=k*h,limit=end,end=end,reason='completed',returned=True,
                               remaining=s['ticks']-end,physical_can_act=end < s['ticks']))
        else:
            need(b['skill_ns'] == 0, 'unexpected skill call')
    need(canonical(trace['grants']) == canonical(grants), 'missing return or wrong end budget')
    delegated = len(grants)
    cam = trace['camera']
    need(natural(cam['ns']) and cam['ns'] > 0 and canonical(cam) == canonical(dict(
        requests=2*(n+delegated), captures=2*n, hits=2*delegated, ns=cam['ns'])), 'frame accounting')
    upper = sum(b['upper_ns'] for b in blocks)
    skill = sum(b['skill_ns'] for b in blocks)
    residual = record['wall_ns'] - upper - skill - cam['ns']
    need(residual > 0 and upper + skill == record['wait_ns'], 'clock overlap or missing wait')
    return dict(episodes=1,ticks=s['ticks'],replays=1,blocks=n,direct=n-delegated,delegated=delegated,
                returned=len(grants),actionable=sum(g['physical_can_act'] for g in grants),
                reads=cam['requests'],captures=cam['captures'],hits=cam['hits'],camera_ns=cam['ns'],
                upper_ns=upper,skill_ns=skill,other_ns=residual,wall_ns=record['wall_ns'],
                sim_ns=record['sim_us']*1000,wait_ns=record['wait_ns'],replay_ns=trace['replay_ns'])


def verify(cat, plan, pin, evidence, seal):
    check_plan(cat,plan,pin)
    need(set(evidence) == {'plan','ledger','traces'} and digest(evidence) == seal and evidence['plan'] == pin,
         'incorrect trace seal or plan')
    ledger = evidence['ledger']
    report = pairs.score(cat, digest(plan['actor']), plan['ids'], plan['commitment'], ledger, digest(ledger))
    total = Counter()
    starts = {s['id']:s for s in pairs.select(cat,plan['ids'])}
    for row,trace in zip(ledger['records'],evidence['traces'],strict=True):
        total.update(audit(starts[row['binding']['pair']], plan['actor'],row,trace))
    return dict(protocol=VERSION, pin=pin, seal=seal, transport=dict(total), report=report)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    sub = cli.add_subparsers(dest='command',required=True)
    f = sub.add_parser('freeze')
    scope = f.add_mutually_exclusive_group(required=True)
    scope.add_argument('--pair',action='append')
    scope.add_argument('--all',action='store_true')
    f.add_argument('--config',required=True,help='SHA-256 of actor configuration including weights')
    f.add_argument('--chunk',type=int,required=True)
    run = sub.add_parser('run')
    run.add_argument('--store',type=Path,required=True,help='existing persistent organizer-owned key store')
    score = sub.add_parser('score')
    score.add_argument('--evidence',type=Path,required=True)
    score.add_argument('--seal',required=True)
    for p in (f,run):
        p.add_argument('--upper',type=Path,required=True)
        p.add_argument('--skill',type=Path)
    for p in (f,run,score):
        p.add_argument('--plan',type=Path,required=True)
    for p in (run,score):
        p.add_argument('--pin',required=True)
    args = cli.parse_args()
    cat = catalog(args.archive)
    if args.command == 'freeze':
        plan = freeze(cat,args.pair,source(args.upper),source(args.skill) if args.skill else None,
                      args.config,args.chunk)
        save(args.plan,plan)
        print(canonical(dict(pin=digest(plan),commitment=plan['commitment'],requests=len(plan['registration']['jobs']))))
        return
    plan = read(args.plan)
    check_plan(cat,plan,args.pin)
    if args.command == 'score':
        print(canonical(verify(cat,plan,args.pin,read(args.evidence),args.seal)))
        return
    need(source(args.upper) == plan['actor']['upper'] and
         (source(args.skill) if args.skill else None) == plan['actor']['skill'], 'adapter drift')
    from vla_diag_pair_runtime import dispatch
    dispatch(cat,plan,args.pin,args.store,args.upper,args.skill)


if __name__ == '__main__':
    main()
