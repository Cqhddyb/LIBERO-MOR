"""Register a trusted JSONL supervisor, run the four-table pilot, or score a sealed ledger offline."""
import argparse
import gzip
import json
from functools import lru_cache
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments/shared'
HERE = SHARED/'codex-322-rua-tabletop-participant'
FIXTURE = SHARED/'codex-321-rua-tabletop-live'
PEER = SHARED/'codex-320-rua-composed-peer'
sys.path[:0] = list(map(str,(ROOT/'scripts',HERE,FIXTURE)))
import read321 as panel
from read321 import bridge, reference, h, pin, need
import vla_diag_rua_fresh as fresh
from vla_diag_rua_fresh import v1, wire, verify_camera

VERSION = 'tabletop-participant-pilot-v1'
PANEL = '2d2ba5f6b2e5bc237f7cb2b2027dbbf01f3d385514dabb4554e3891a5f0116ac'
EIGHT = 'e66329fddb544f8773ee1cdb20e883a91d4c87fc0df768dda7302a70109391cf'


def protocol():
    files = [Path(__file__),HERE/'host322.py',FIXTURE/'read321.py',v1.LIVE/'score300.py',
             panel.CONTROL/'read319.py',panel.CONTROL/'run319.py',reference.PARENT/'read318.py',
             reference.PARENT/'run318.py',reference.frames.SOURCE/'run267.py',reference.ORIGINAL/'run293.py',
             Path(reference.opportunities.__file__),PEER/'peer320.py']
    return pin([fresh.protocol(),{p.name:h.sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files}])


@lru_cache(None)
def inputs():
    questions = panel.panel()
    need(pin(questions)==PANEL,'different pilot roster')
    tickets = reference.roster('pilot',panel.PILOT)
    jobs = panel.read(reference.frames.SOURCE/'plan.json.gz')['jobs']
    return [(q,t,jobs[t['source']['index']]) for q in questions for t in [tickets[4*(q['index']//2)]]]


def make_plan(participant,program):
    cfg = bridge.manifest('composed','direct',participant,program)
    need(pin([q for q,_,_ in inputs()])==PANEL,'changed roster')
    return dict(schema=VERSION,protocol=protocol(),roster=PANEL,panel='four-table-pilot',config=cfg,
                reference=panel.SEALED,ids=list(range(16)),hz=20,boundaries=[280,560,840],timeout_s=120,
                camera='two-fresh-pairs-per-question',worker_receipts=participant==EIGHT)


def freeze(participant,peer):
    cfg = bridge.freeze('composed','direct',participant,peer)
    return make_plan(participant,cfg['peer'])


def check_plan(plan,lock):
    cfg = plan['config']
    need(pin(make_plan(cfg['participant'],cfg['peer']))==pin(plan)==lock,'changed plan, program or source')


def validate(plan,rows):
    """No matched outcomes on this path. Validate all sessions before opening the outcome bank."""
    need(type(rows) is list and len(rows)==16,'missing positions')
    events = []
    for (q,_,j),row in zip(inputs(),rows,strict=True):
        need(set(row)=={'index','registration','receipt','reset_ns','elapsed_ns','physical','camera','replay','events'}
             and row['registration']['state']==j['end'],'extra fields or wrong reset')
        v1.validate(q,plan,row)
        verify_camera(row)
        ds = row['receipt']['decisions']
        need(type(row['events']) is list and len(row['events'])==len(ds),'events from a different session')
        for d,e in zip(ds,row['events'],strict=True):
            need(d['wait_ns']<=plan['timeout_s']*10**9 and all(c['wait_ns']<=
                 plan['config']['seconds_per_inner_exchange']*10**9 for c in e['calls']),'response timeout')
        events.extend(row['events'])
    traffic = bridge.verify(rows,events,plan['config'])
    grants = bridge.packet.handbacks(rows)
    need(traffic['outer_questions']==32-grants['first_invalid'] and
         traffic['peer_calls']==48-grants['first_invalid'],'unaccounted subquestion')
    return grants,events,traffic


def switches(tab,records):
    """Mark opportunities before counting model successes, along both axes of the same 2 x 2."""
    op = reference.opportunities
    base = op.summarize(tab)['pairs']
    cells = {k:op.paths(k[2],k[1],v) for k,v in tab.items()}
    result = {}
    for axis,groups in base.items():
        fixed = 1 if axis=='fixed_goal' else 2
        pairs = [[k for k in tab if k[0]==s and k[fixed]==b] for s,b in sorted({(k[0],k[fixed]) for k in tab})]
        need(len(pairs)==8 and all(len(pair)==2 for pair in pairs),'invalid paired axis')
        result[axis] = {}
        for metric,counts in groups.items():
            required = [pair for pair in pairs if op.category([cells[k] for k in pair],metric)=='must_switch']
            need(len(required)==counts['must_switch'],'opportunity count drift')
            def both(key):
                return sum(all(records[k][1][key] for k in pair) for pair in required)
            result[axis][metric] = dict(physical=counts,both_first_correct=both('first_ok'),
                 both_commands_correct=both('command_ok'),both_completed=both(metric),
                 both_correct_and_completed=both('correct_'+metric))
    return result


def first_readouts(q,state,event):
    loc,intent = [bridge.probe.decode(c['answer'],'direct') for c in event['calls']]
    requested = q['goal'][1]=='r'
    resolved = state in ('ready','wrong_bin')
    actual = requested if state=='ready' else not requested
    a = resolved and loc==actual
    b = intent==requested
    valid = resolved and loc is not None and intent is not None
    return dict(location_scorable=resolved,location_correct=a,intent_correct=b,
                invalid_location=loc is None,invalid_intent=intent is None,both_valid_and_resolved=valid,
                both_readouts_correct=a and b,both_wrong_action_correct=valid and not (a or b))


def score(doc,lock,seal,worker=None):
    plan,rows = doc['plan'],doc['records']
    check_plan(plan,lock)
    need(set(doc)=={'plan','records','digest'} and pin(doc)==seal and pin(rows)==doc['digest'],'ledger drift')
    grants,events,traffic = validate(plan,rows)
    calls = []
    need(plan['worker_receipts']==(worker is not None),'missing dedicated receipts or undeclared worker data')
    if worker is not None:
        sys.path.insert(0,str(PEER))
        import peer320
        need(set(worker)=={'gate','calls'} and pin(peer320.identity())==EIGHT,'incorrect worker evidence')
        peer320.gate(worker['gate'])
        calls = worker['calls']
        traffic = peer320.reconcile(rows,events,plan['config'],calls)
    # From here down, only the offline reader has access to matched controls.
    import score300 as cards
    bank = panel.read(panel.CONTROL/'pilot.json.gz')
    need(pin(bank)==plan['reference'],'different physical outcomes')
    reference.report('pilot',panel.PILOT,bank)
    tab,records,answers = {},{},[]
    for (q,_,_),row in zip(inputs(),rows,strict=True):
        key = q['slot'],q['goal'],q['initial']
        offset = 4*(q['index']//2)
        tab[key] = fresh.control(q,row,bank[offset:offset+4])
        state,flags = records[key] = cards.flags(q,row,tab[key])
        bits = first_readouts(q,state,row['events'][0])
        need(flags['first_ok']==(bits['both_readouts_correct'] or bits['both_wrong_action_correct']),
             'decision inconsistent with location and intent')
        answers.append(bits)
    results = cards.summarize(records)
    clocks = cards.timing(rows,dict(calls=calls))
    if not calls:
        clocks['worker_per_call'] = None
    clocks['camera_including_close_ns'] = cards.stats([verify_camera(r) for r in rows])
    ticks = sum(r['replay']['ticks'] for r in rows)
    need(ticks==280*grants['issued'] and clocks['sim']['total']==50_000_000*ticks,'nonphysical time')
    distinct = len({c['question'] for e in events for c in e['calls']})
    return dict(schema=VERSION,plan=lock,seal=seal,positions=len(rows),resets=4,grants=grants,ticks=ticks,
                timing=clocks,adapter=traffic,participant_archive=pin(worker) if worker is not None else None,
                fresh_pair_renders=2*len(events),replay_pair_renders=len(events),distinct_inner=distinct,
                repeated_inner=traffic['peer_calls']-distinct,first={k:sum(a[k] for a in answers) for k in answers[0]},
                switches=switches(tab,records),score=results)


def archive(path):
    raw = path.read_bytes()
    if path.suffix=='.gz':
        raw = gzip.decompress(raw)
    doc = json.loads(raw,object_pairs_hook=wire.strict_object)
    need(raw==wire.encode(doc)+b'\n','noncanonical archive')
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode',required=True)
    create,run,check = (modes.add_parser(x) for x in ('freeze','run','score'))
    create.add_argument('--participant',required=True,help='digest of the model and runtime specification')
    for cmd in (create,run):
        cmd.add_argument('--peer',required=True,type=Path,help='absolute path to a trusted executable')
        cmd.add_argument('--out',required=True,type=Path)
    for cmd in (run,check):
        cmd.add_argument('--plan',required=True)
    check.add_argument('--ledger',required=True,type=Path)
    check.add_argument('--seal',required=True)
    check.add_argument('--worker',type=Path)
    check.add_argument('--worker-seal')
    args = parser.parse_args()
    if args.mode=='freeze':
        plan = freeze(args.participant,args.peer)
        args.out.mkdir(mode=0o700)
        wire.save(args.out/'plan.json',plan)
        print(pin(plan))
    elif args.mode=='run':
        root = args.out.resolve(strict=True)
        plan = v1.read(root/'plan.json')
        check_plan(plan,args.plan)
        import host322
        host322.run(root,plan,args.peer)
    else:
        worker = archive(args.worker) if args.worker else None
        need((args.worker is None)==(args.worker_seal is None) and
             (args.worker is None or pin(worker)==args.worker_seal),'worker seal mismatch')
        print(wire.encode(score(archive(args.ledger),args.plan,args.seal,worker)).decode())


if __name__=='__main__':
    main()
