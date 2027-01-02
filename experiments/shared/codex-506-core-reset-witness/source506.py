"""Optional Git check of the public code path, not an attestation of any host runtime."""
import ast
from hashlib import sha256
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]
CORE = 'experiments/shared/vla-diag-four-suite-core-probes/'
RUN = 'experiments/shared/vla-diag-multimodel-and-pace/run_multimodel_core_and_pace.py'
REVS = ('5c505ae4','e185f8a3','96582a14','8e8e3abe','b217dd17','8f41eb16','bc03b85a')


def require(ok, label):
    if not ok:
        raise ValueError(label)


def text(rev, path):
    return subprocess.check_output(['git','show',rev+':'+path], cwd=ROOT).decode().replace('\r\n','\n')


def part(src, name):
    node, = [n for n in ast.parse(src).body if getattr(n,'name',None) == name]
    return ast.get_source_segment(src,node)


def path_record(rev):
    judge = text(rev,CORE+'auditable_verifier.py')
    loader = text(rev,CORE+'run_feasibility_audit.py')
    values = {n:part(judge,n) for n in ('make_deterministic_env','apply_c1_state_transform','reset_and_handover',
              'state_sha256','check_sim_healthy','eval_predicate_conjunction')}
    values['load_task_assets'] = part(loader,'load_task_assets')
    values['core_spec'] = text(rev,CORE+'core_spec.py')
    values['wrapper'] = text(rev,'libero/libero/envs/env_wrapper.py')
    values['zero'], = [x for x in judge.splitlines() if x.startswith('ZERO_OPEN_ACTION = ')]
    body = part(judge,'run_audited_episode')
    call, = [n for n in ast.walk(ast.parse(body)) if isinstance(n,ast.Call) and
             isinstance(n.func,ast.Name) and n.func.id == 'reset_and_handover']
    values['call'] = ast.get_source_segment(body,call)
    require('settle_steps: int = 10' in values['reset_and_handover'] and
            'seed=int(episode_spec["seed"])' in values['call'], 'reset arguments')
    return {k:sha256(v.encode()).hexdigest() for k,v in values.items()}


def check():
    base = path_record(REVS[0])
    for rev in REVS[1:]:
        require(path_record(rev) == base, 'public reset source drift: '+rev)
    for rev in ('e185f8a3','8e8e3abe','bc03b85a'):
        body = part(text(rev,RUN),'run_gate03_audit')
        require(all(x in body for x in ('t0 = CORE_TASKS[0]', 'load_task_assets(t0)',
              'raw_obs, h_state = reset_and_handover(', 'env, init_states[0], seed=61000, goal_predicates=t0.goal_predicates',
              '"handover_state_sha256": h_state')), 'Gate key changed')
    return base


if __name__ == '__main__':
    print('Git only:',len(check()),'reset components matched across',len(REVS),'source snapshots; 3 Gate keys checked')
