"""Recompute command-to-target effects from closed branches. No model, replay or task generation."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-460-rua-recovery-dose')]
import vla_diag_rua as cli
import vla_diag_rua_handover_effect as e
import recovery460 as recovery
import recount460 as independent
from recovery460 import d, digest, need, read, PHASES

MODES = ('clean','stall','half')
TAPE_PIN = 'd39295ab436fa4e47e5ac1535d87c9143eae17e7b27de462d90ed6aac1bfb4fc'
REPORT_PIN = '2a5585a71528f5d0f45a79f2cf179a057a857281802cfe36155a283c0207f2db'


def sources(archive):
    # The original readers also authenticate other evidence such as the S branch;
    # only K, L and the original live A episode enter this diagnostic panel.
    ref = recovery.report(archive)
    need(digest(ref)==independent.NATIVE,'different paired receipt')
    ctx = d.live.locked(archive)
    parts = [d.live.check(ctx,part) for part in PHASES]
    report = d.live.summarize([r for part in parts for r in part['rows']])
    need(digest(report)==cli.LIVE_REPORT,'different live receipt')
    starts = {s['id']:s for s in ctx[0]['starts']}
    for phase in PHASES:
        old = d.live.originals(phase)
        before = d.published(d.LIVE,phase)
        current = d.published(d.HERE,'live-'+phase)
        for mode,k,l,a in [('clean',old['clean_keep'],old['clean_retry'],before['clean']),
                ('stall',old['stall_keep'],old['stall_retry'],before['stall']),
                ('half',d.published(d.GAIN,phase)['hybrid'],d.published(d.HERE,phase)['L1'],current)]:
            book = read(d.HERE/'live.json')['calls'][phase] if mode=='half' else read(d.LIVE/'plan.json')['batches'][phase][mode]['calls']
            for i,(turn,call) in enumerate(zip(a['turns'],book,strict=True)):
                bundle = {'K':k,'L':l,'A':a['evidence']}
                job = k['ledger']['records'][i]['binding']
                name,side = job['pair'],job['side']
                need((name,side)==('400-'+str(d.branch.PHASES[phase][i//2]),i%2) and
                     call['control']==bundle['A']['ledger']['records'][i]['binding']['key'] and
                     turn['packet']==call['packet'] and type(turn['value']) is type(call['stalled']) is bool,
                     'condition or turn binding')
                pick = 'L' if turn['value']==call['stalled'] else 'K'
                yield starts[name],side,mode,i,bundle,pick


def extract(store,ev,i):
    r,t = ev['ledger']['records'][i],ev['traces'][i]
    j = r['binding']
    path = store/j['key']
    need(path.resolve(strict=True)==path and read(path/'issued.spent')==j['key'] and
         e.sha((path/'input.bddl').read_bytes())==j['bddl'] and read(path/'trace.json')==t and
         read(path/'replay.spent')==dict(commands=t['commands'],motion=t['replayed']), 'private binding')
    raw = (path/'applied.bin').read_bytes()
    e.commands(raw,t)
    before = dict(record=r,trace={k:v for k,v in t.items() if k not in ('replayed','replay_ns')})
    if 'proposals' in ev:
        before['proposal'] = d.g.proof(j['key'],(path/'proposal.bin').read_bytes(),raw,t['blocks'],e.H)
        need(before['proposal']==ev['proposals'][i], 'gain receipt')
    need(read(path/'measured.json')==before,'different measured session')
    return raw


def units(start,side,mode,i,bundle,pick,spent):
    need(start['axis']=='reference' and side in (0,1) and mode in MODES and pick in ('K','L') and
         set(bundle)==set('KLA'),'unexpected pairing')
    records,traces,grades = {},{},{}
    prefix = None
    for arm,ev in bundle.items():
        r,t = ev['ledger']['records'][i],ev['traces'][i]
        job = r['binding']
        common = {k:v for k,v in job.items() if k!='key'}
        if prefix is None:
            prefix = common
        need(prefix==common and (job['pair'],job['side'],job['request'])==(start['id'],side,start['requests'][side])
             and job['key'] not in spent and t['screen']==job['screen']==digest(start['screen'])
             and r['sim_us']==14000000 and 0<r['wall_ns']<120*10**9 and t['replay_ns']>0 and
             t['replayed']==digest(d.h.motion(start,r,t)),'unpaired or unverified session')
        spent.add(job['key'])
        take = arm=='L' or arm=='A' and pick=='L'
        n = 8 if take else 10
        need([b['writer'] for b in t['blocks']]==['skill']*n+['direct']*(14-n) and len(t['grants'])==n and
             all(g==dict(start=j*20,end=(j+1)*20,limit=(j+1)*20,reason='completed',remaining=280-(j+1)*20,
                         returned=True,physical_can_act=True) for j,g in enumerate(t['grants'])), 'unexpected control')
        grade,_ = d.h.pairs.judge(start,side,r['signals'])
        second = independent.judge(r['signals'],side,-start['screen']['start']['gaps_um'][side])
        need(all(grade[k]==v for k,v in second.items() if k!='protected') and
             second['protected']==(grade['first_other'] is not None),'independent verdict disagreement')
        records[arm],traces[arm] = r,t
        grades[arm] = {k:grade[k] for k in ('strict','nominal20','low_impact','final_gap_um')}
    d.live.check_branch(records['A']['binding'],records['A'],traces['A'],bundle[pick],i,pick=='L')
    need(grades[pick]==grades['A'],'selected outcome drift')
    return records,traces,grades


def counts(rows,arm):
    n = len(rows)
    a = [z['effects'][arm] for z in rows]
    pairs = Counter((z['grade']['K']['strict'],z['grade'][arm]['strict']) for z in rows)
    def distribution(items):
        return {str(k):v for k,v in Counter(x for x in items if x is not None).items()}
    return dict(n=n,strict=sum(z['grade'][arm]['strict'] for z in rows),
                nominal20=sum(z['grade'][arm]['nominal20'] for z in rows),
                available_failures=pairs[False,False]+pairs[False,True],rescued=pairs[False,True],
                at_risk=pairs[True,False]+pairs[True,True],harmed=pairs[True,False],
                both_pass=pairs[True,True],both_fail=pairs[False,False],
                first_writer=distribution(z['first_writer'] for z in a),
                first_action=distribution(z['first_action'] for z in a),
                contact_changed=sum(z['first_target_contact_difference'] is not None for z in a),
                target_response={str(t):sum(z['responses_um'][str(t)]['confirmed'] is not None for z in a)
                                 for t in e.THRESHOLDS},
                onset_lag_ticks=distribution(z['onset_minus_action_ticks'] for z in a),
                confirmation_after_decision_ms=distribution(z['confirmation_after_decision_ms'] for z in a))


def report(archive,*,store=None,proof=None):
    need((store is None)!=(proof is None),'specify exactly one source')
    if proof is not None:
        need(digest(proof)==TAPE_PIN,'unbound private timing receipt')
    else:
        need(store.resolve(strict=True)==store and store.is_dir() and not store.is_relative_to(d.h.ROOT)
             and not (store/'STOP').exists(),'invalid private store')
    used,seen,rows,timing = set(),set(),[],{}
    for start,side,mode,i,bundle,pick in sources(archive):
        rs,ts,g = units(start,side,mode,i,bundle,pick,used)
        key = start['id']+':'+str(side)+':'+mode
        need(key not in seen,'duplicate request')
        seen.add(key)
        if store is not None:
            tapes = {k:extract(store,v,i) for k,v in bundle.items()}
            need(tapes[pick]==tapes['A'],'real selection differs from paired branch')
            delta = {a:e.differences(tapes['K'],tapes[a],ts['K'],ts[a]) for a in 'LA'}
        else:
            delta = proof[key]
        need(set(delta)=={'L','A'} and (pick!='L' or delta['L']==delta['A']), 'wrong selected contrast')
        timing[key] = delta
        outcomes = {a:e.response(ts['K'],ts[a],rs['K']['signals'],rs[a]['signals'],delta[a],target=2) for a in 'LA'}
        rows.append(dict(id=key,pick=pick,mode=mode,grade=g,live_returns=len(ts['A']['grants']),effects=outcomes))
    need(len(rows)==48 and len(used)==144 and (proof is None or set(proof)==seen),'incomplete panel')
    results = {}
    for mode in MODES:
        part = [r for r in rows if r['mode']==mode]
        need(len(part)==16,'incomplete condition')
        l,a = counts(part,'L'),counts(part,'A')
        results[mode] = dict(decisions=len(part),live_returns=sum(r['live_returns'] for r in part),
            early_direct=sum(r['pick']=='L' for r in part),baseline_strict=sum(r['grade']['K']['strict'] for r in part),
            alternative=l,live=a,opportunities=l['rescued'],rescued=a['rescued'],vulnerable=l['harmed'],harmed=a['harmed'])
    return dict(version='matched-motion-reach-v1',starts=8,requests=16,prior_executions=144,new_executions=0,
                motion_receipt=digest(timing),summary=results,rows=rows,pace=None),timing


def example(archive=None):
    with cli.archive402(archive) as path:
        doc,_ = report(path,proof=read(HERE/'motion.json'))
    need(digest(doc)==REPORT_PIN and read(HERE/'results.json')==doc, 'report drift')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pairs-zip',type=Path)
    args = ap.parse_args()
    doc = example(args.pairs_zip)
    print(digest(doc))
    print(json.dumps(doc['summary'],indent=2))
