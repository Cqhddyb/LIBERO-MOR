"""Compile, enumerate and check generated BDDL with no simulator or registered tasks."""
from hashlib import sha256
from importlib.metadata import version
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(HERE.parent/'codex-333-rua-open-control')]
import vla_diag_atlas_depth_alignment as task
from reset333 import STACK, VIEWS, encode, pin, require as need, save, valid

ARMS = ('move-a', 'move-b', 'idle')
PHASES = {'pilot': range(4), 'rest': range(4, 96)}
RULE = 'measured-gap-closed-side-osc-v1'
PARSER = ROOT/'libero/libero/envs/bddl_utils.py'


def read(path):
    raw = path.read_bytes()
    raw = gzip.decompress(raw) if path.suffix == '.gz' else raw.replace(b'\r\n', b'\n')
    value = json.loads(raw)
    need(raw == encode(value)+b'\n', 'noncanonical or duplicate keys: '+path.name)
    return value


def source_pins():
    files = [HERE/f'{name}367.py' for name in ('plan', 'audit', 'run')]
    files += [ROOT/f'scripts/vla_diag_atlas{suffix}.py' for suffix in ('', '_slide', '_depth_alignment')]
    files += [HERE.parent/path for path in (
        'codex-031-atlas/native_reset.py', 'codex-031-atlas/bank_audit.py',
        'codex-155-atlas-fixture-commissioning/dev155.py', 'codex-155-atlas-fixture-commissioning/motion155.py',
        'codex-213-atlas-slide-handoff/run213.py', 'codex-213-atlas-slide-handoff/card213.py',
        'codex-333-rua-open-control/reset333.py')]
    env = PARSER.parent
    files += [PARSER, env/'env_wrapper.py', env/'bddl_base_domain.py']
    files += [env/f'problems/libero_{stem}_manipulation.py' for stem, *_ in task.atlas.ARENAS.values()]
    return {f.relative_to(ROOT).as_posix(): sha256(f.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
            for f in files}


def group(i):
    left, right = [task.generate(i, role)[0] for role in (0, 1)]
    need(all(left[k] == right[k] for k in ('index', 'seed', 'graph', 'items', 'zones_mm', 'atoms'))
         and left['semantic'] == right['semantic'][::-1], 'role swap changed scene')
    requests = [left['request'], right['request']]
    return dict(index=i, seed=left['seed'], graph=left['graph'], requests=requests,
                keys=[pin([task.VERSION, RULE, requests, a]) for a in ARMS])


def schedule():
    rows = [group(i) for i in range(len(task.STARTS))]
    need(len(rows) == len({r['seed'] for r in rows}) == 96 and len({r['graph'] for r in rows}) == 24 and
         len({q for r in rows for q in r['requests']}) == 192 and len({a for r in rows for a in r['keys']}) == 288,
         'duplicate task or control')
    return dict(version=task.VERSION, rule=RULE, views=list(VIEWS), renderer='glfw-256-initial-only',
                stack=STACK, python='3.10.22', hz=20, settle=30, horizon=task.TICKS, wall_ns=task.WALL_NS,
                phases={k: list(v) for k,v in PHASES.items()}, arms=list(ARMS), sources=source_pins(), groups=rows)


def locked():
    spec = schedule()
    need(encode(spec) == encode(read(HERE/'plan.json')), 'source or plan drift')
    return pin(spec)


def check_spec(job, spec):
    stem, table, kind, _ = task.atlas.ARENAS[job['room']]
    names = job['items']
    need(spec['problem_name'] == f'libero_{stem}_manipulation' and spec['fixtures'] == {kind: [table]} and
         spec['objects'] == {n:[n+'_1'] for n in names} and len(spec['regions']) == 5 and
         spec['obj_of_interest'] == [o+'_1' for o in job['semantic']] and
         ' '.join(spec['language_instruction']) == job['instruction'] and
         spec['initial_state'] == [['on', n+'_1', table+'_slot_'+n] for n in names] and
         spec['goal_state'] == [job['atoms'][job['role']]], 'native syntax mismatch')
    for n, (x, y, w) in job['zones_mm'].items():
        cell = spec['regions'][table+'_'+n]
        need(cell['target'] == table and cell['ranges'] == [[(x-w)/1000, (y-w)/1000, (x+w)/1000, (y+w)/1000]],
             'wrong native region')


def syntax():
    from tempfile import TemporaryDirectory
    from runpy import run_path
    need(all(version(k) == v for k,v in STACK.items()), 'wrong native parser stack')
    parse = run_path(str(PARSER))['robosuite_parse_problem']
    marks, meanings = set(), set()
    with TemporaryDirectory() as tmp:
        for i in range(96):
            for j in (0, 1):
                job, text = task.generate(i, j)
                mark = job['bddl']
                path = Path(tmp)/(mark+'.bddl')
                path.write_bytes(text.encode())
                check_spec(job, parse(str(path)))
                marks.add(mark)
                meanings.add(tuple(job['semantic']))
    # Multiple layouts may share text, but all BDDL files must be distinct.
    need(len(marks) == 192 and len(meanings) == 12 and
         not {'libero', 'mujoco', 'robosuite', 'torch'} & set(sys.modules), 'duplicate or unexpected import')
    print('native BDDL:', len(marks), 'ordered meanings:', len(meanings), 'pins:', pin(sorted(marks)))


if __name__ == '__main__':
    if sys.argv[1:] == ['--syntax']:
        syntax()
    else:
        if sys.argv[1:] == ['--freeze']:
            save(HERE/'plan.json', schedule())
        else:
            need(len(sys.argv) == 1, 'unknown option')
        print('plan', locked())
