"""Offline same-start cadence x displacement check. Not a physical judge or a leaderboard.

Use strict outcomes from the organizer's verified Stage 7 runs. Nothing here
establishes contact, displacement delivery, a model's training history or latency.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

SCHEMA = 'vla-diag-joint-stress-v1'
BASE = Path(__file__).resolve().parents[1]
MANIFEST = BASE/'experiments/shared/vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json'
SOURCE = '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745'
IDENTITY = 'dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84'
TASKS = {'spatial_00_between_plate_ramekin','spatial_03_next_to_cookie_box','object_03_chocolate_pudding',
         'object_05_ketchup','goal_03_put_bowl_on_plate','goal_06_put_cream_cheese_in_bowl',
         'l10_02_mug_microwave_close','l10_07_two_mugs_left_right_plates'}
LOCK, LIVE = 'lockstep','pace_budgeted_realtime'
PROFILES = {'native':(LOCK,LIVE,'synthetic_100ms','synthetic_250ms'), 'pose_tool':(LOCK,LIVE)}
CLEAN, SHIFT = 's0','C3a_displacement'
CELLS = ('lock_clean','lock_shift','timed_clean','timed_shift')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def pin(x):
    return sha256(encode(x)).hexdigest()


def unique(items):
    d = dict(items)
    require(len(items)==len(d),'repeated JSON field')
    return d


def load(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def align(rows):
    """Align by registered pair identity, never by the observed score or adjacent rows."""
    clean,shift = {},{}
    require(len(rows)==len({r['episode_id'] for r in rows})==39, 'not the full 39 conditions')
    for r in rows:
        require(r['probe'] in (CLEAN,SHIFT) and r['task_uid'] in TASKS and type(r['init_index']) is int
                and r['init_index'] in range(3), 'unknown condition')
        by_group = clean if r['probe']==CLEAN else shift
        group = r['pair_group_id']
        require(group not in by_group,'duplicate start within condition')
        by_group[group] = r
    require(len(clean)==24 and len(shift)==15 and set(shift)<=set(clean), 'unmatched conditions')
    require({(r['task_uid'],r['init_index']) for r in clean.values()}==set(product(TASKS,range(3))),
            'missing clean start')
    require(set(Counter(r['task_uid'] for r in shift.values()).values())=={3}, 'incomplete source task')
    fields = ('suite','suite_task_index','task_uid','init_index','instruction','seed','max_steps','primary_targets')
    for key,r in shift.items():
        require(all(encode(r[f])==encode(clean[key][f]) for f in fields), 'different start: '+key)
    return [(clean[g],s) for g,s in shift.items()], [x['episode_id'] for g,x in clean.items() if g not in shift]


@lru_cache(maxsize=1)
def schedule():
    raw = MANIFEST.read_bytes().replace(b'\r\n',b'\n')
    require(sha256(raw).hexdigest()==SOURCE,'unexpected manifest file')
    m = json.loads(raw,object_pairs_hook=unique)
    require(m['manifest_sha256']==IDENTITY and m['seal_audit']['sealed_holdout_touched'] is False,
            'unknown manifest')
    rows = [r for r in m['episodes'] if r['task_uid'] in TASKS and r['init_index']<3 and r['probe'] in (CLEAN,SHIFT)]
    return rows,*align(rows)


def rate(k,n):
    return dict(count=k,total=n,fraction=k/n if n else None)


def transitions(pairs):
    c = Counter(pairs)
    keep,loss,gain,fail = (c[k] for k in ('11','10','01','00'))
    require(keep+loss+gain+fail==sum(c.values()),'non-binary outcome')
    return dict(n=sum(c.values()),before=keep+loss,after=keep+gain,both_pass=keep,
                lost=loss,gained=gain,both_fail=fail,retention=rate(keep,keep+loss))


def four(words):
    counts = Counter(words)
    require(len(words)>0 and all(type(w) is str and len(w)==4 and set(w)<=set('01') for w in counts), 'bad tetrad')
    masks = {''.join(m):counts[''.join(m)] for m in product('01',repeat=4)}
    return dict(n=len(words),passed={k:sum(w[i]=='1' for w in words) for i,k in enumerate(CELLS)},patterns=masks,
                joint_loss_given_three=rate(counts['1110'],counts['1110']+counts['1111']),
                joint_loss_all=rate(counts['1110'],len(words)),all_pass=counts['1111'],
                joint_pass_despite_other_failure=sum(w[3]=='1' and w!='1111' for w in words),
                clean_timing=transitions(w[0]+w[2] for w in words),
                shifted_timing=transitions(w[1]+w[3] for w in words))


def contrast(ref,timed):
    rows,pairs,unmatched = schedule()
    tasks = defaultdict(list)
    for a,b in pairs:
        x,y = a['episode_id'],b['episode_id']
        word = ref[x]+ref[y]+timed[x]+timed[y]
        tasks[a['task_uid']].append((a['init_index'],word))
    per_task,without = {},{}
    for task in tasks:
        per_task[task] = [w for _,w in sorted(tasks[task])]
        smaller = four([w for t,group in tasks.items() if t!=task for _,w in group])
        without[task] = {k:smaller[k] for k in ('joint_loss_given_three','joint_loss_all','all_pass')}
    return dict(all_39=transitions(ref[r['episode_id']]+timed[r['episode_id']] for r in rows),
                no_shift_control_9=transitions(ref[k]+timed[k] for k in unmatched),
                matched=four([w for group in per_task.values() for w in group]),
                by_task_init_012=per_task,leave_one_task_out=without)


def enrollment(profile,participant):
    require(profile in PROFILES and type(participant) is str and len(participant)==64 and
            set(participant)<=set('0123456789abcdef'), 'expected participant configuration digest')
    return dict(schema=SCHEMA,manifest=IDENTITY,profile=profile,participant=participant,
                episode_ids=[r['episode_id'] for r in schedule()[0]],tracks=list(PROFILES[profile]))


def score(doc,plan,seal):
    """Explicit keyed rows may arrive in any order. Check complete coverage before slicing."""
    require(type(doc) is dict and set(doc)=={'registration','rows'} and pin(doc)==seal, 'result commitment')
    reg = doc['registration']
    require(type(reg) is dict and pin(reg)==plan and reg==enrollment(reg.get('profile'),reg.get('participant')),
            'registration mismatch')
    expected = set(product(reg['episode_ids'],reg['tracks']))
    require(type(doc['rows']) is list and len(doc['rows'])==len(expected), 'incomplete track set')
    scores = defaultdict(dict)
    for r in doc['rows']:
        require(type(r) is dict and set(r)=={'episode_id','track','strict'} and type(r['strict']) is bool,
                'strict must be a verified boolean')
        key = r['episode_id'],r['track']
        require(key in expected,'duplicate or unknown outcome')
        expected.remove(key)
        scores[key[1]][key[0]] = '1' if r['strict'] else '0'
    require(not expected, 'missing position')
    return dict(schema=SCHEMA,plan=plan,seal=seal,profile=reg['profile'],order=list(CELLS),
                tracks={k:contrast(scores[LOCK],scores[k]) for k in reg['tracks'] if k!=LOCK})


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--register',choices=PROFILES)
    mode.add_argument('--panel',type=Path)
    cli.add_argument('--participant')
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    args = cli.parse_args()
    if args.register:
        if args.plan or args.seal:
            cli.error('register before observing results')
        reg = enrollment(args.register,args.participant)
        print(encode(dict(plan=pin(reg),registration=reg)).decode())
    else:
        if args.participant or not args.plan or not args.seal:
            cli.error('supply independently retained --plan and --seal')
        print(encode(score(load(args.panel),args.plan,args.seal)).decode())
