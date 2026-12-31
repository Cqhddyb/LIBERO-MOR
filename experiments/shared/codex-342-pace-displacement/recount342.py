"""Rebuild the registered examples from the original public archives, never a simulator."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
B3 = SHARED/'codex-024-b3'
RU = SHARED/'codex-024-rua'
TEN = B3/'ten_policy'
RELEASE = SHARED/'codex-079-multimodel-ten-policy-canonical-release/release'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(B3),str(RU),str(SHARED/'codex-081-full-process-core-paired-matrix')]
import vla_diag_joint_stress as joint
from vla_diag_joint_stress import require, encode, load, pin, transitions, LOCK, LIVE
import audit_expansion as native
import audit_rua as agent
import paired_matrix

LEDGER = 'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f'
POSE = '567473b7f1adaf3c9b1b73c03443cd2f4c6bbf447eee1a93ac1064fc72f2b816'


def bound(path,stamp):
    require(sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()==stamp,'archive drift: '+path.name)
    return load(path)


def breadth(bits,rows):
    require(len(bits)==len(rows)==560 and set(bits)<=set('01-'), 'Core shape')
    outcomes = {e['episode_id']:b for b,e in zip(bits,rows,strict=True)}
    clean = defaultdict(dict)
    paired = defaultdict(list)
    for e,b in zip(rows,bits,strict=True):
        ref = outcomes[e['paired_clean_id']]
        require(ref in '01', 'missing clean assignment')
        if e['probe']=='s0':
            task,idx = e['task_uid'],e['init_index']
            require(b==ref and idx not in clean[task], 'duplicate clean')
            clean[task][idx] = int(b)
        else:
            paired[e['probe']].append(ref+b)
    require(len(clean)==20 and all(set(v)==set(range(5)) for v in clean.values()), 'clean coverage')
    counts = {k:sum(v.values()) for k,v in clean.items()}
    hist = Counter(counts.values())
    probes = {}
    for probe,values in paired.items():
        nc = sum(v.endswith('-') for v in values)
        require(nc in (0,len(values)), 'mixed NC within a probe')
        probes[probe] = dict(planned=len(values),nc=nc,matched=None if nc else transitions(values))
    require(sum(v['planned'] for v in probes.values())==460,'probe coverage')
    return dict(strict=sum(counts.values()),any_task_count=20-hist[0],all_five_task_count=hist[5],
                by_task=counts,success_hist_0_to_5=[hist[i] for i in range(6)],probes=probes)


def scored(profile,identity,rows):
    reg = joint.enrollment(profile,identity)
    doc = dict(registration=reg,rows=rows)
    return joint.score(doc,pin(reg),pin(doc))


def pose(pace,paired):
    doc = bound(RU/'pairs.json',POSE)
    agent.verify_bridge()
    require(agent.select(load(joint.MANIFEST),False)==pace, 'tool schedule drift')
    stats = agent.summarize(doc,pace,load(RU/'smoke.json')['agent'])
    stats['ledger_sha256'] = agent.sha(encode(doc)+b'\n')
    require(stats==load(RU/'summary.json') and stats['cpu_exact']==78,'pose audit')
    handovers = {r['episode_id']:r['handover'] for r in doc['rows']}
    require(all(handovers[a['episode_id']]==handovers[b['episode_id']] for a,b in paired), 'different tool start')
    rows = [{k:r[k] for k in ('episode_id','track','strict')} for r in doc['rows']]
    return scored('pose_tool',pin(doc['agent']),rows)


def report():
    pace,pairs,extra = joint.schedule()
    manifest = load(joint.MANIFEST)
    matrix = paired_matrix.build_matrix(manifest)['rows']
    core,original = native.specs()
    require(pace==original and [e['episode_id'] for e in matrix]==[e['episode_id'] for e in core], 'source order')
    by_id = {e['episode_id']:e for e in matrix}
    for e in matrix:
        b = by_id[e['paired_clean_id']]
        require(b['probe']=='s0' and all(b[k]==e[k] for k in ('task_uid','suite','pair_group_id','seed','init_index')),
                'invalid Core pair')
    source = bound(TEN/'ledger.json',LEDGER)
    require(source==bound(RELEASE/'ledger.json',LEDGER), 'published cohort drift')
    verified = native.verify(TEN)
    require(verified['core_n']==5255 and verified['pace_n']==1560, 'source denominators')
    models = {}
    for mid in (*native.BASE,*native.SHARDS):
        record = source['models'][mid]
        card = load(RELEASE/f'diagnostic_card_{mid}.json')
        require(card['model_id']==mid and card['card_sha256']==record['card_sha256']==
                native.dc.canonical_json_sha256({k:v for k,v in card.items() if k!='card_sha256'}), 'release card')
        rows = [dict(episode_id=r['episode_id'],track=k,strict=b=='1') for k in joint.PROFILES['native']
                for r,b in zip(pace,record['tracks'][k],strict=True)]
        info = scored('native',record['card_sha256'],rows)
        totals = info['tracks'][LIVE]['all_39']
        src = verified['pace_paired'][mid]
        require((totals['before'],totals['after'],totals['lost'],totals['gained'])==
                (src['lockstep'],src['realtime'],src['lost'],src['gained']), 'timing totals disagree')
        models[mid] = dict(name=card['display_name'],core=breadth(record['core'],matrix),cadence=info)
    return dict(schema=joint.SCHEMA,source_native=LEDGER,source_pose=POSE,manifest=joint.IDENTITY,
                matched_ids=[[a['episode_id'],b['episode_id']] for a,b in pairs],
                unmatched_clean_ids=extra,native=models,pose_agent=pose(pace,pairs))


def display(rep):
    print('native: clean/100, any/20, all/20, 39 lock->pace, 15 L0 L1 T0 T1, 1110/three, passes despite, all four')
    def row(mid,info,core):
        rt = info['tracks'][LIVE]
        n = rt['all_39']
        m = rt['matched']
        q = m['joint_loss_given_three']
        print(mid,*core, str(n['before'])+'->'+str(n['after']),*(m['passed'][k] for k in joint.CELLS),
              str(q['count'])+'/'+str(q['total']) if q['total'] else 'NA',m['joint_pass_despite_other_failure'],m['all_pass'])
    for mid,item in rep['native'].items():
        row(mid,item['cadence'],[item['core'][k] for k in ('strict','any_task_count','all_five_task_count')])
    row('separate_pose_agent',rep['pose_agent'],['-','-','-'])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new',type=Path,help='fresh export; default verifies the published example')
    args = cli.parse_args()
    rep = report()
    if args.new:
        with args.new.open('xb') as fp:
            fp.write(encode(rep)+b'\n')
    else:
        require(encode(rep)==encode(load(HERE/'cards.json')), 'changed report')
    print(pin(rep))
    display(rep)
