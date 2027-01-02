"""Generate the old-front-only treatment; never issue requests or generate new control."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-476-rua-carry-compensation'))
import score476 as base
from queries476 import bank, card, digest, need, read, source, sha, canonical, valid
from score476 import q
import vla_diag_rua_camera_age as guard
import vla_diag_rua_rgb_tool as rgb

CONTROL = '3d251132ef20c0a605a3639ba3c5be2d99aa78f580f62c2bcd16558413ed8cc5'
SUPPORT = '9c14a56cbb5d540d66050413e43e9bbcce56abc1cd3546acf2560235fbd9223b'
FRESH = '060a4f18cadf7646fe90bdbadc6eabfd39595f76e2b770cf28e00acab67474a3'


def layout(episode):
    return tuple(guard.Stamp(episode, view, tick) for tick, view in bank.VIEWS[2:])


def audit_packet(episode, refs, received, positions):
    """This regression uses a known mapping from delivered slot to actual capture."""
    stamps = layout(episode)
    need(len(refs) == len(received) == len(positions) == 3, 'not three images')
    for slot, pos in enumerate(positions):
        need(type(pos) is int and 0 <= pos < 3 and received[slot] == refs[pos], 'not the injected source')
        guard.require(stamps[slot], stamps[pos], received[slot], refs[slot])


def intervene(job):
    before, current, wrist = job['images']
    need(len({before, current, wrist}) == 3 and all(map(valid, job['images'])), 'unverified matched source')
    # Intervention occurs at transport only. No role, tick, answer or dose enters the wire header.
    images = [before, before, wrist]
    return dict(job, images=images, header=sha(q.src.wire.header(job['text'], images)))


def controls():
    cfg = read(q.HERE/'questions.json')
    plan = read(q.HERE/'plan.json')
    doc = bank.parent.ref.read(q.HERE/'physical.json.gz')
    need(digest(cfg) == FRESH and digest(doc) == SUPPORT and digest(plan) == q.PLAN, 'wrong baseline')
    jobs, points = base.shared_inputs(plan, bank.original(), doc, cfg)
    turns = read(q.HERE/'turns.json')
    verified = q.check_answers(cfg, jobs, turns)
    verdict, rows = base.evaluate(points, verified)
    need(digest(read(q.HERE/'report.json')) == CONTROL and digest(turns) == read(q.HERE/'report.json')['turns']
         and digest(rows) == read(q.HERE/'report.json')['ledger'] and verdict['physical_points'] == 32,
         'unsealed control')
    return cfg, jobs, points, verified


def build(frames=None):
    cfg, baseline, points, original = controls()
    need(bank.VIEWS[2:] == [(125, 'agentview'), (146, 'agentview'), (146, 'robot0_eye_in_hand')],
         'wrong camera order')
    jobs = sorted(map(intervene, baseline), key=lambda job: job['header'])
    seen = q.history()
    for item in cfg['registration']:
        q.old.v.a.register(seen, item)
    history = digest({k:sorted(v) for k,v in seen.items()})
    counts = {k:len(v) for k,v in seen.items()}
    recorded = read(HERE/'questions.json')['registration'] if frames is None else None
    reg = []
    for n, job in enumerate(jobs):
        packet = recorded[n]['packet'] if frames is None else sha(q.packet(job, frames))
        item = q.old.prior.a.manifest_item(dict(header=job['header'], packet=packet))
        need(valid(packet) and item['key'] == digest([q.ACTOR, packet]), 'bad packet')
        q.old.v.a.register(seen, item)
        reg.append(item)
    need(len(reg) == 64 and len({j['header'] for j in jobs}) == 64 and
         all(len(seen[k]) == counts[k]+64 for k in counts), 'overlap or missing registration')
    plan = dict(version='old-front-only-v1', actor=q.ACTOR, gate=q.GATE, control=CONTROL, fresh=FRESH,
                physical=SUPPORT, requested=[125,146,146], taken=[125,125,146], hz=20,
                history=history, counts=counts, registration=reg, queries=digest(jobs),
                sources={p.name:source(p) for p in map(Path, (__file__, guard.__file__, rgb.__file__,
                                                             q.__file__, base.__file__))})
    return plan, jobs, points, original


def locked():
    data = build()
    need(canonical(data[0]) == canonical(read(HERE/'questions.json')), 'input commitment mismatch')
    return data


if __name__ == '__main__':
    plan, jobs, points, _ = locked()
    print(digest(plan), 'new questions', len(jobs), 'physical handoffs', len(points), 'history', plan['counts'])
