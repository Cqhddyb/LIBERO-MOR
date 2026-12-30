"""Opt-in live RUA host: retain the renderer, never share a pixel across reads."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-305-rua-live-camera'
sys.path[:0] = [str(HERE), str(Path(__file__).resolve().parent)]
import vla_diag_rua_online as v1
from vla_diag_rua_online import api, h, need, pin, wire
from capture305 import verify_camera

PROFILE = 'rua-live-fresh-pairs-v1'


def protocol():
    files = (Path(__file__), HERE/'capture305.py', HERE/'host305.py')
    return pin([v1.protocol(), {f.name: h.sha(f.read_bytes().replace(b'\r\n', b'\n')) for f in files}])


def upgrade(base):
    return dict(base, schema=PROFILE, protocol=protocol(), camera=dict(contexts_per_reset=1,
                fresh_pairs_per_question=2, pixel_hits=0, replay='separate-process-new-renderer'))


def freeze(panel, identity, worker):
    return upgrade(v1.freeze(panel, identity, worker))


def check_plan(plan, lock):
    canonical = upgrade(v1.make_plan(plan['panel'], plan['identity'], plan['program']))
    need(pin(canonical) == pin(plan) == lock, 'wrong plan, profile or program')


def control(q, row, paths):
    # Reconstruct both complete and censored physical commitments independently of the supervisor.
    h.base.crossed(paths)
    doc = row['receipt']
    tab, proofs = {}, {}
    for branch in paths:
        t, physical = branch['ticket'], branch['physical']
        arm = t['arm']
        need(t['slot'] == q['slot'] and t['branch'] == q['initial'] and branch['replay'] == pin(physical),
             'control replay or identity mismatch')
        tab[arm] = h.judge.adjudicate(q['goal'], h.judge.names(t['scene']), arm, physical['streams'],
                                      physical['events'], physical['modes'])
        proofs[arm] = physical
    if doc['arm'] is None:
        n = len(doc['returns'])
        partial = proofs['regrasp_a' if doc['decisions'][0]['value'] == 'true' else 'keep']
        ref = {k: partial[k][:n] for k in ('commands', 'states', 'ends')}
    else:
        ref = proofs[doc['arm']]
    need(pin(ref) == row['physical'] and ref['ends'] == [g['end']['state'] for g in doc['returns']]
         and pin(tab.get(doc['arm'])) == pin(doc['outcome']), 'physical trace or verdict changed')
    return tab


def score(submission, lock):
    import audit300
    import score300 as cards
    plan, rows = submission['plan'], submission['records']
    check_plan(plan, lock)
    need(set(submission) == {'plan','records','digest'} and type(rows) is list and
         pin(rows) == submission['digest'], 'bad ledger')
    roster = v1.p.public()
    need(pin(roster) == plan['roster'], 'wrong hand-back roster')
    bank = audit300.reference()
    records, camera = {}, []
    for i, row in zip(plan['ids'], rows, strict=True):
        q = roster[i]
        v1.validate(q, plan, row)
        camera.append(verify_camera(row))
        first = 4*(i//2)
        tab = control(q, row, bank[first:first+4])
        records[q['slot'], q['goal'], q['initial']] = cards.flags(q, row, tab)
    clocks = cards.timing(rows, dict(calls=[]))
    clocks.update(worker_per_call=None, renderer_close_ns=cards.stats([x['camera']['close_ns'] for x in rows]),
                  camera_including_close_ns=cards.stats(camera))
    questions = sum(len(x['receipt']['decisions']) for x in rows)
    return dict(profile=PROFILE, panel=plan['panel'], plan=lock, digest=pin(rows), positions=len(rows),
                ticks=sum(x['replay']['ticks'] for x in rows), questions=questions,
                grants=sum(len(x['receipt']['returns']) for x in rows), timing=clocks,
                primary_camera=dict(contexts=len(rows), productions=2*questions, hits=0),
                score=None if plan['panel']=='selftest' else cards.summarize(records))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='action', required=True)
    make = commands.add_parser('freeze')
    make.add_argument('--panel', required=True, choices=v1.PANELS)
    make.add_argument('--identity')
    run = commands.add_parser('run')
    check = commands.add_parser('score')
    check.add_argument('--ledger', type=Path, required=True)
    for cmd in (make, run):
        cmd.add_argument('--out', type=Path, required=True)
        cmd.add_argument('--worker', type=Path)
    for cmd in (run, check):
        cmd.add_argument('--plan', required=True)
    args = cli.parse_args()
    if args.action == 'freeze':
        plan = freeze(args.panel, args.identity, args.worker)
        args.out.mkdir(mode=0o700)
        wire.save(args.out/'plan.json', plan)
        print(pin(plan))
    elif args.action == 'run':
        root = args.out.resolve(strict=True)
        plan = v1.read(root/'plan.json')
        check_plan(plan, args.plan)
        import host305
        host305.run(root, plan, args.worker)
    else:
        print(wire.encode(score(v1.read(args.ledger), args.plan)).decode())


if __name__ == '__main__':
    main()
