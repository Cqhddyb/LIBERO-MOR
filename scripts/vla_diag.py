"""Self-service, source-checkout VLA-Diag Core evaluation. Not a leaderboard submission."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / 'experiments' / 'shared'
CORE = SHARED / 'vla-diag-four-suite-core-probes'
MULTI = SHARED / 'vla-diag-multimodel-and-pace'
sys.path[:0] = [str(CORE), str(MULTI)]
from core_spec import assert_seal_compliance
from diagnostic_card import (
    build_diagnostic_card,
    canonical_json_sha256,
    resolve_probe_applicability,
)
from expansion_contract import MANIFEST_HASH, check_manifest, resolve_egl_device

SMOKE = 'goal_03_put_bowl_on_plate__init4'
EXT, WRIST = 'agentview_image', 'robot0_eye_in_hand_image'
PROP = {'robot0_eef_pos': 3, 'robot0_eef_quat': 4, 'robot0_gripper_qpos': 2}
SCHEMA = 'vla-diag-self-check-v1'


def need(condition, why):
    if not condition:
        raise ValueError(why)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, doc):
    with p.open('x', encoding='utf8', newline='\n') as f:
        json.dump(doc, f, allow_nan=False, indent=2, sort_keys=True)
        f.write('\n')


def contract(i):
    need(
        set(i) == {'name', 'revision', 'wrist', 'uses_language', 'uses_proprio', 'horizon'},
        'Interface keys',
    )
    need(
        all(type(i[k]) is bool for k in ('wrist', 'uses_proprio', 'uses_language'))
        and all(isinstance(i[k], str) and 0 < len(i[k].strip()) <= 128 for k in ('name', 'revision'))
        and type(i['horizon']) is int
        and 1 <= i['horizon'] <= 220,
        'Malformed interface',
    )
    return dict(
        display_name=i['name'],
        rgb_views=[EXT, WRIST] if i['wrist'] else [EXT],
        uses_language=i['uses_language'],
        uses_proprio=i['uses_proprio'],
        nc_verified=False,
        native_replan_horizon=i['horizon'],
        control_hz=20,
    )


def selection(mode, spec):
    need(mode in ('smoke', 'core'), 'Unknown split')
    assert_seal_compliance()
    m = json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes())
    check_manifest(m)
    offered = [
        e
        for e in m['episodes']
        if mode == 'core' or (e['pair_group_id'] == SMOKE and e['probe'] in ('s0', 'C2_rebind'))
    ]
    need(len(offered) == (560 if mode == 'core' else 2), 'Split drift')
    eps, skipped = [], Counter()
    for ep in offered:
        if resolve_probe_applicability(ep['probe'], spec)['status'] == 'NC':
            skipped[ep['probe']] += 1
        else:
            eps.append(ep)
    return eps, dict(skipped)


def encode(obs, spec):
    # Construct the request by inclusion, never by dropping a handful of private fields.
    state, frames = {}, []
    if spec['uses_language']:
        need(isinstance(obs['instruction'], str), 'Instruction')
        state['instruction'] = obs['instruction']
    if spec['uses_proprio']:
        for k, n in PROP.items():
            x = np.asarray(obs[k])
            need(x.shape == (n,) and np.isfinite(x).all(), 'Proprioception')
            state[k] = x.tolist()
    for k in spec['rgb_views']:
        im = obs[k]
        need(im.shape == (256, 256, 3) and im.dtype == np.uint8, 'Expected unrotated 256x256 RGB')
        frames.append(im.tobytes())
    header = dict(op='predict', state=state, views=spec['rgb_views'])
    return json.dumps(header, allow_nan=False).encode() + b'\n' + b''.join(frames)


class Client:
    model_id = 'external_local'

    def __init__(self, proc, path):
        self.proc, self.queue = proc, deque()
        self.info = self.exchange(b'')
        need(self.info['file_sha256'] == digest(path), 'Adapter changed during load')
        self.spec = contract(self.info['interface'])

    def exchange(self, msg):
        if msg:
            self.proc.stdin.write(msg)
            self.proc.stdin.flush()
        reply = self.proc.stdout.readline(1 << 20)
        need(reply.endswith(b'\n'), 'Adapter exited or oversized reply; check stderr')
        data = json.loads(reply)
        if 'error' in data:
            raise ValueError(data['error'])
        return data

    def reset(self, **_):
        # No task ID, task name, episode seed, goal predicate or evaluation state crosses this boundary.
        self.queue.clear()
        need(self.exchange(b'{"op":"reset"}\n') == {'reset': True}, 'Reset')

    def predict(self, obs):
        r = self.exchange(encode(obs, self.spec))
        a = np.asarray(r['chunk'], dtype=np.float32)
        need(
            a.shape == (self.spec['native_replan_horizon'], 7)
            and np.isfinite(a).all()
            and abs(a).max() <= 1
            and 0 <= r['ms'] < float('inf'),
            'Invalid action chunk',
        )
        return a, r['ms']

    def infer_step(self, obs):
        called, ms = not self.queue, 0.0
        if called:
            chunk, ms = self.predict(obs)
            self.queue.extend(chunk)
        return dict(replan_called=called, infer_ms=ms, action=self.queue.popleft())

    def smoke_check(self):
        obs = {k: np.zeros(n, dtype=np.float32) for k, n in PROP.items()}
        obs.update(
            instruction='Put the bowl on the plate',
            robot0_eef_quat=np.array([0.0, 0.0, 0.0, 1.0]),
            **{k: np.full((256, 256, 3), 128, np.uint8) for k in (EXT, WRIST)},
        )
        self.reset()
        a, _ = self.predict(obs)
        self.reset()
        b, _ = self.predict(obs)
        need(np.array_equal(a, b), 'First chunk changed after reset; pin RNG and clear recurrent state')


@contextmanager
def worker(args):
    path = args.adapter.resolve(strict=True)
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE='1',
        CUDA_VISIBLE_DEVICES='' if args.gpu is None else str(args.gpu),
    )
    for key in ('LIBERO_CONFIG_PATH', 'MUJOCO_EGL_DEVICE_ID', 'PYTHONPATH'):
        env.pop(key, None)
    with subprocess.Popen(
        [args.worker_python, str(HERE / 'vla_diag_worker.py'), str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=env,
    ) as proc:
        try:
            yield Client(proc, path)
            proc.stdin.close()
            need(proc.wait(timeout=60) == 0, 'Worker shutdown failed')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def binding_counts(signatures):
    """Joint events, not a quotient of marginal counts or an internal mechanism claim."""
    if signatures['status'] != 'evaluated':
        return {'status': signatures['status']}

    def count(group):
        cells = Counter()
        for item in group:
            for key, requested in (('swap_A', 'A'), ('swap_B', 'B')):
                actual = item['cells'][key]
                need(actual in ('A', 'B', 'other', 'none'), 'Unknown first-grasp class')
                label = 'target' if actual == requested else 'partner' if actual in ('A', 'B') else actual
                cells[label, item['strict_outcomes'][key]] += 1
        return dict(
            quartets=len(group),
            swapped_trials=2 * len(group),
            signatures=dict(Counter(item['signature'] for item in group)),
            first_grasp={
                k: dict(strict=cells[k, True], not_strict=cells[k, False])
                for k in ('target', 'partner', 'other', 'none')
            },
        )

    rows = signatures['quartets']
    by_task = defaultdict(list)
    for row in rows:
        by_task[row['task_uid']].append(row)

    def strata(group):
        both = [q for q in group if all(q['strict_outcomes'][k] for k in ('orig_A', 'orig_B'))]
        return dict(all=count(group), both_original_strict=count(both))

    return dict(status='evaluated', **strata(rows), by_task={k: strata(g) for k, g in by_task.items()})


def probe_readouts(rows):
    clean = {r['pair_group_id']: r for r in rows if r['probe'] == 's0'}
    per_probe, task_hits = defaultdict(Counter), Counter()
    for r in rows:
        ref = clean[r['pair_group_id']]
        a, b = ref['score']['strict'], r['score']['strict']
        if r['probe'] == 's0':
            task_hits[r['task_uid']] += int(b)
            continue
        per_probe[r['probe']][('both' if b else 'lost') if a else ('gained' if b else 'neither')] += 1
    return dict(
        paired_vs_s0={
            p: {k: c[k] for k in ('both', 'lost', 'gained', 'neither')} for p, c in per_probe.items()
        },
        clean_hits_by_task=dict(task_hits),
        tasks_at_least_1_to_5=[sum(v >= i for v in task_hits.values()) for i in range(1, 6)]
        if len(clean) == 100
        else None,
        cause='not_identified_by_behavior',
        training_exposure='unverified',
        architecture_limitation='unverified',
    )


def rebuild(root):
    meta = json.loads((root / 'run.json').read_bytes())
    need(
        meta['schema'] == SCHEMA and meta['manifest_sha256'] == MANIFEST_HASH and meta['official'] is False,
        'Protocol drift',
    )
    spec = contract(meta['adapter']['interface'])
    eps, nc = selection(meta['split'], spec)
    expected = {e['episode_id']: e for e in eps}
    ledger, replay = root / 'episodes.jsonl', root / 'replay.json'
    need(
        meta['ledger_sha256'] == digest(ledger)
        and meta['replay_sha256'] == digest(replay)
        and meta['nc'] == nc,
        'Artifact changed',
    )
    rows = [json.loads(s) for s in ledger.read_bytes().splitlines()]
    rep = json.loads(replay.read_bytes())
    for data in (rows, rep['replays']):
        need(
            len(data) == len(eps) and {r['episode_id'] for r in data} == set(expected),
            'Incomplete or duplicate IDs',
        )
    need(
        rep['model_id'] == Client.model_id
        and all(rep[k] == len(eps) for k in ('n_replayed', 'n_passed', 'n_terminal_state_exact')),
        'Incomplete replay totals',
    )
    need(
        all(
            all(a[k] is True for k in ('passed', 'terminal_state_exact', 'score_match', 'handover_match'))
            for a in rep['replays']
        ),
        'Bad CPU replay',
    )
    starts = {}
    motion = any('motion' in r for r in rows) or any('motion_sha256' in a for a in rep['replays'])
    if motion:
        from motion_trace import receipt
        receipts = {a['episode_id']: a.get('motion_sha256') for a in rep['replays']}
    for r in rows:
        e = expected[r['episode_id']]
        need(
            all(
                r[k] == e[k]
                for k in (
                    'suite',
                    'task_uid',
                    'task_name',
                    'init_index',
                    'instruction',
                    'probe',
                    'dimension',
                    'primary_targets',
                    'seed',
                    'pair_group_id',
                )
            ),
            'Metadata mismatch',
        )
        need(
            r['cpu_replay_passed'] is True
            and r['cpu_terminal_state_exact'] is True
            and r['score']['horizon'] == e['max_steps']
            and type(r['score']['strict']) is bool,
            'Invalid record',
        )
        if motion:
            need('motion' in r and receipt(e, r) == receipts[r['episode_id']], 'Missing or mismatched motion receipt')
        if r['probe'] in ('s0', 'C2_rebind', 'C1_spatial', 'C1C2_swapped_B'):
            layout = (r['pair_group_id'], r['probe'] in ('C1_spatial', 'C1C2_swapped_B'))
            need(
                starts.setdefault(layout, r['handover_state_sha256']) == r['handover_state_sha256'],
                'Unmatched rebind handover',
            )
    return assemble_card(rows, meta, spec)


def assemble_card(rows, meta, spec):
    """Aggregate already validated rows. Untrusted self-check bundles must go through rebuild()."""
    card = build_diagnostic_card(
        Client.model_id, rows, contracts_payload={'models': {Client.model_id: spec}}, provenance=meta
    )
    # A task can already reach the goal without a stable grasp. Use the actual intersection,
    # not the ratio of two marginal counts. This applies only to the new local-report schema.
    entry = card['failure_stage_attribution']['clean_s0_funnel']['transport_goal_reached']
    joint = sum(
        r['probe'] == 's0'
        and r['score']['goal_first'] is not None
        and r['score']['grasp_first'] is not None
        for r in rows
    )
    n = entry['n_cond_grasp']
    entry.update(k_goal_and_grasp=joint, rate_cond_grasp=round(joint / n, 6) if n else None)
    card.update(schema_version=SCHEMA, diagnostics=probe_readouts(rows))
    card['diagnostics']['binding'] = binding_counts(card['spatial_language_signatures'])
    card.pop('card_sha256')
    card['card_sha256'] = canonical_json_sha256(card)
    return card


@contextmanager
def device(gpu):
    if gpu is None:
        yield
        return
    import fcntl

    need(gpu >= 0, 'Invalid GPU')
    lock = os.open(
        f'/tmp/vla-diag-{os.getuid()}-gpu{gpu}.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
    )
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def smi(q):
            return subprocess.check_output(
                ['nvidia-smi', '-i', str(gpu), '--format=csv,noheader,nounits', q], text=True, timeout=20
            ).strip()

        mem, util = map(int, smi('--query-gpu=memory.used,utilization.gpu').split(','))
        need(
            mem < 100 and util == 0 and not smi('--query-compute-apps=pid'), 'Require an idle dedicated GPU'
        )
        os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(gpu))
        yield
    finally:
        os.close(lock)


def execute(args):
    os.environ.update(MUJOCO_GL='egl', PYOPENGL_PLATFORM='egl', __GL_THREADED_OPTIMIZATIONS='0')
    egl = resolve_egl_device(args.gpu)
    os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl), CUDA_VISIBLE_DEVICES='')
    from run_multimodel_core_and_pace import run_core560_shard

    root = args.out
    root.mkdir(parents=True, exist_ok=False)
    with worker(args) as c, tempfile.TemporaryDirectory(dir=root) as tmp:
        c.smoke_check()
        eps, nc = selection(args.split, c.spec)
        run_core560_shard(
            c,
            c.spec,
            {'episodes': eps},
            root / 'episodes.jsonl',
            root / 'replay.json',
            num_shards=1,
            shard_id=0,
            scratch_dir=Path(tmp),
            egl_gpu_id=egl,
            record_motion=args.motion,
        )
    save(
        root / 'run.json',
        dict(
            schema=SCHEMA,
            split=args.split,
            adapter=c.info,
            nc=nc,
            official=False,
            manifest_sha256=MANIFEST_HASH,
            ledger_sha256=digest(root / 'episodes.jsonl'),
            replay_sha256=digest(root / 'replay.json'),
        ),
    )
    card = rebuild(root)
    save(root / 'card.json', card)
    show(card)
    print('Self-check only:', args.split, len(eps), 'exact CPU replays. Card:', root / 'card.json')


def show(card):
    for name, result in card['dimensions'].items():
        fraction = f'{result["k_strict"]}/{result["n_episodes"]}' if result['n_episodes'] else '-'
        print(f'{name:16} {fraction:>9}  {result["status"]}')
    print('Pace: untested. Training exposure vs. architecture: not identified.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('check', 'run', 'verify', 'stages', 'motion'):
        a = sub.add_parser(name)
        if name in ('check', 'run'):
            a.add_argument(
                '--adapter', type=Path, required=True, help='Trusted Python file with INTERFACE and Policy'
            )
            a.add_argument('--worker-python', default=sys.executable)
            a.add_argument('--gpu', type=int, required=name == 'run')
            a.add_argument('--split', choices=('smoke', 'core'), default='smoke')
        if name == 'run':
            a.add_argument('--motion', action='store_true', help='Record and CPU-verify same-object motion events')
        if name != 'check':
            a.add_argument('--out', type=Path, required=True)
    for name, description in [('sensors', 'Matched sensor controls, first completion and retention'),
                              ('binding', 'Joint first choices and strict completion across both layouts'),
                              ('attempts', 'Separate carried grasps, target paths and strict endpoints')]:
        view = sub.add_parser(name, help=description)
        view.add_argument('--out', required=True, type=Path)
        view.add_argument('--markdown', action='store_true', help='Show compact tables instead of JSON')
        if name in ('binding', 'attempts'):
            view.add_argument('--before', type=Path, help='Compare against a matched self-check')
    compare = sub.add_parser('compare', help='Paired outcomes and regressions on common self-check IDs')
    compare.add_argument('--before', required=True, type=Path)
    compare.add_argument('--after', required=True, type=Path)
    markdown = sub.add_parser('report', help='Verified Markdown diagnostic card, optionally against a baseline')
    markdown.add_argument('--out', required=True, type=Path)
    markdown.add_argument('--before', type=Path)
    args = p.parse_args()
    if args.cmd in ('sensors', 'attempts', 'binding'):
        from vla_diag_compare import verified
        if args.cmd == 'attempts' and args.before:
            from vla_diag_attempt_changes import report, render
            data = report(verified(args.before), verified(args.out))
        elif args.cmd == 'attempts':
            from vla_diag_attempts import attempt_report as build, render
            data = build(*verified(args.out))
        elif args.cmd == 'binding':
            from vla_diag_binding import binding_report as build, render
            data = build(*verified(args.out), before=verified(args.before) if args.before else None)
        else:
            from vla_diag_sensors import sensor_report as build, render
            data = build(*verified(args.out))
        if args.markdown:
            print(render(data), end='')
        else:
            print(json.dumps(data, allow_nan=False, sort_keys=True, indent=2))
        return
    if args.cmd == 'report':
        from vla_diag_report import report as markdown_report
        print(markdown_report(args.out, args.before), end='')
        return
    if args.cmd == 'compare':
        from vla_diag_compare import compare_runs
        print(json.dumps(compare_runs(args.before, args.after), allow_nan=False, sort_keys=True, indent=2))
        return
    if args.cmd in ('verify', 'stages', 'motion'):
        card = rebuild(args.out)
        need(card == json.loads((args.out / 'card.json').read_bytes()), 'Card mismatch')
        if args.cmd in ('stages', 'motion'):
            if args.cmd == 'motion':
                from vla_diag_motion import motion_report as report
            else:
                from vla_diag_stages import stage_report as report

            data = (args.out / 'episodes.jsonl').read_bytes()
            meta = card['provenance']
            need(hashlib.sha256(data).hexdigest() == meta['ledger_sha256'], 'Ledger changed')
            rows = [json.loads(line) for line in data.splitlines()]
            print(json.dumps(report(rows, card), allow_nan=False, sort_keys=True, indent=2))
            return
        show(card)
        print('Rebuilt', card['card_sha256'], 'from ledger, not a new physics replay')
        return
    need(__debug__, 'Do not disable assertions')
    with device(args.gpu):
        if args.cmd == 'check':
            with worker(args) as c:
                c.smoke_check()
                eps, nc = selection(args.split, c.spec)
                print(
                    json.dumps(
                        dict(
                            adapter=c.info,
                            split=args.split,
                            applicable=len(eps),
                            nc=nc,
                            probes=Counter(e['probe'] for e in eps),
                            physical_runs=0,
                        ),
                        indent=2,
                    )
                )
        else:
            execute(args)


if __name__ == '__main__':
    main()
