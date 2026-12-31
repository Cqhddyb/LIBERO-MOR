"""Independent count from strict vectors, with no imports from the benchmark or scorer."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
PANEL = {
    'physical': 's0 C3a_displacement C3b_grasp_slip',
    'mask_control': 's0 C4a_exo_bg_ctrl C4a_exo_target_occl',
    'occlusion': 's0 C4a_exo_target_occl C5a_transient_occl',
    'all_sensors': 's0 C4a_exo_bg_ctrl C4a_exo_target_occl C4b_wrist_blackout C4c_proprio_offset',
    'changed_request': 's0 C2_rebind C1_spatial C1C2_swapped_B',
}


def check(ok):
    if not ok:
        raise ValueError('witness disagrees with archive or projection')


def source(rel, ref):
    raw = (SHARED / rel).read_bytes().replace(b'\r\n', b'\n')
    check(sha256(raw).hexdigest() == ref)
    return json.loads(raw)


def verify(card, episodes, answers):
    assigned, passed = defaultdict(set), defaultdict(set)
    missing = set()
    for e, bit in zip(episodes, answers, strict=True):
        key = e['task_uid'], e['init_index']
        probe = e['probe']
        check(key not in assigned[probe] and bit in ('0','1','-'))
        assigned[probe].add(key)
        if bit == '1':
            passed[probe].add(key)
        elif bit == '-':
            missing.add(probe)
    check(len(answers)==560 and len(assigned['s0'])==100 and card['clean']==len(passed['s0']))
    check(card['applicable']==560-answers.count('-')==560-sum(len(assigned[k]) for k in missing))
    check(card['nc']==sorted(missing) and set(card['panels'])==set(PANEL))
    for panel, names in PANEL.items():
        p = card['panels'][panel]
        keys = names.split()
        eligible = set.intersection(*(assigned[k] for k in keys))
        tasks = sorted({t for t,i in eligible})
        check(5*len(tasks)==len(eligible) and p['scheduled_tasks']==tasks and p['probes']==keys)
        skip = [k for k in keys if k in missing]
        check(p['nc']==skip)
        if skip or not eligible:
            check(p['summary'] is p['by_task'] is None and p['status']==('NC' if skip else 'no_support'))
            continue
        hits = [passed[k] & eligible for k in keys]
        across = set.intersection(*hits)
        seen = set.intersection(*({task for task,i in s} for s in hits))
        same = {task for task,i in across}
        check(p['status']=='evaluated' and sorted(p['by_task'])==tasks)
        lo = hi = 0
        levels = [0]*5
        for task in tasks:
            slots = [(task,i) for i in range(5)]
            words = [''.join(str(int(key in successes)) for key in slots) for successes in [*hits,across]]
            sizes = [w.count('1') for w in words]
            n = sizes.pop()
            low, high = max(0, 5 - sum(5-x for x in sizes)), min(sizes)
            check(p['by_task'][task]==dict(columns=words[:-1], hits=sizes, common=words[-1],
                                           joint=n, lower=low, upper=high))
            lo += low
            hi += high
            for j in range(n):
                levels[j] += 1
        check(p['summary']==dict(tasks=len(tasks), slots=len(eligible), marginal_strict=list(map(len,hits)),
                                 joint_strict=len(across), joint_given_clean=len(across)/len(hits[0]) if hits[0] else None,
                                 lower=lo, upper=hi, each_condition_somewhere=len(seen),
                                 joint_at_least_1_to_5=levels, no_common_slot_despite_each_passing=sorted(seen-same)))


def main():
    doc = json.loads((HERE/'cards.json').read_bytes())
    eps = source('vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                 '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')['episodes']
    cohort = source('codex-079-multimodel-ten-policy-canonical-release/release/ledger.json',
                    'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f')['models']
    check(len(cohort)==10 and cohort.keys()==doc['native'].keys())
    for key,item in cohort.items():
        card = doc['native'][key]
        check(card['source_card']==item['card_sha256'])
        verify(card, eps, item['core'])
    ext = source('codex-030-benchmark-execution/external_core.json',
                 '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af')
    check(ext['fields']['score'][0]=='strict' and doc['external_03']['source_card']==ext['card_sha256'])
    by_position = sorted(ext['rows'])
    check([r[0] for r in by_position]==list(range(560)) and all(type(r[1]) is bool for r in by_position))
    verify(doc['external_03'], eps, ''.join(str(int(r[1])) for r in by_position))
    print('Matched each slot, task count, bound and denominator: 10 native, plus adapter 03 separately')


if __name__ == '__main__':
    main()
