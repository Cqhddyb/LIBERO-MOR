"""Self-contained evaluator entry point inside the signed-off alignment export."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vla_diag_atlas_depth_alignment as task
from vla_diag_atlas_depth_alignment import need


def read(path):
    def unique(fields):
        obj = dict(fields)
        need(len(fields) == len(obj), 'duplicate field')
        return obj
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def load(pin):
    payload = (HERE/'catalog.json').read_bytes()
    need(sha256(payload).hexdigest() == pin, 'changed catalog')
    data = json.loads(payload)
    need(data['version'] == task.VERSION, 'wrong version')
    requests = []
    indices = []
    for entry in data['starts']:
        i = entry['index']
        indices.append(i)
        for j in (0,1):
            job, text = task.generate(i, j)
            need(job['seed'] == entry['seed'] and job['request'] == entry['requests'][j] and
                 task.atlas.sha(text) == job['bddl'], 'compiler or request drift')
            requests.append(job['request'])
    need(indices == sorted(set(indices)) and task.atlas.sha(task.atlas.canonical(requests)) == data['requests'],
         'changed order or eligibility')
    return data


def entry(data, index, role):
    job, text = task.generate(index, role)
    starts = [s for s in data['starts'] if s['index'] == index]
    need(len(starts) == 1, 'not a qualified paired start')
    s = starts[0]
    return dict(request=job['request'], index=index, role=role, seed=s['seed'], start=s['reference'],
                bddl=job['bddl'], hz=20), job['instruction'], text


def judge(data, record):
    need(type(record) is dict and set(record) == {'binding', 'wall_ns', 'signals'}, 'wrong record schema')
    b = record['binding']
    expected, _, _ = entry(data, b['index'], b['role'])
    need(task.atlas.canonical(expected) == task.atlas.canonical(b), 'task or reset mismatch')
    need(type(record['wall_ns']) is int and 0 < record['wall_ns'] < task.WALL_NS, 'invalid control wall')
    assigned, other = [task.score(record['signals'], b['start']['gap_um'], j) for j in (b['role'], 1-b['role'])]
    return dict(request=b['request'], assigned=assigned, swapped_diagnostic_only=other, certified_model_score=False)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin', required=True, help='independent SHA-256 of catalog.json bytes')
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--list', action='store_true')
    group.add_argument('--export', nargs=3, metavar=('INDEX', 'ROLE', 'DIR'))
    group.add_argument('--judge', type=Path)
    opt = cli.parse_args()
    data = load(opt.pin)
    if opt.list:
        result = dict(qualified_indices=[r['index'] for r in data['starts']], requests=2*len(data['starts']))
    elif opt.export:
        index, role, folder = opt.export
        binding, prompt, bddl = entry(data, int(index), int(role))
        path = Path(folder)
        path.mkdir(exist_ok=False)
        for name, content in [('instruction.txt', prompt), ('generated.bddl', bddl),
                              ('binding.json',task.atlas.canonical(binding)+'\n')]:
            with (path/name).open('xb') as out:
                out.write(content.encode('utf8'))
        result = dict(request=binding['request'], instruction=prompt)
    else:
        result = judge(data,read(opt.judge))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
