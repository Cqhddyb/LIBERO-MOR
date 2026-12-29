"""Independent recount of public transport evidence. Python standard library only."""
from collections import Counter
import math

MODES = ('f32','q127','q7')


def check(ok, label):
    if not ok:
        raise ValueError(label)


def rebuild(raw):
    proc = raw['physical']['process']
    t = proc['terminal']
    (target,grabs), = proc['stable_grips'].items()
    contact = t['terminal_contact_steps']
    side = proc['collateral']
    collision = side['contact_ticks']
    displaced = any(max(b['max_mm'],b['max_deg']) > 10+1.e-9 for b in side['by_body'].values())
    risk = displaced or collision>=3
    clean = t['goal_maintained'] and not contact
    loose = t['goal_maintained'] and not t['terminal_disallowed']
    weak = t['goal_maintained'] and target not in contact and not risk
    first = weak and clean and collision==0 and len(grabs)==1 and len(proc['close_segments'])==1
    check(proc['protocol']=='atlas-process-v1' and clean is t['strict'] and loose is t['relaxed'] and
          (not risk) is side['minimal_effect'] and weak is proc['quality']['tolerant'] and
          first is proc['quality']['first_pass'] and bool(grabs)==(t['grasp_first'] is not None), 'event disagreement')
    reached = t['strict_first']
    check(t['horizon']==280 and (reached is None or type(reached) is int and 10<=reached<=280), 'invalid onset')
    eligible = reached is not None and reached<=260
    check(t['followed'] is eligible and (type(t['strict20']) is bool if eligible else t['strict20'] is None)
          and (not clean or reached is not None), 'hold requires a full opportunity')
    gap = t['any_later_strict_loss']
    if reached is None:
        check(gap is None, 'loss without an onset')
    else:
        check(type(gap) is bool and (clean or gap) and (t['strict20'] is not False or gap), 'missing loss')
        # After a passed hold a loss needs another tick; restoring strict then needs ten clean ticks.
        if gap:
            check(reached+20*int(t['strict20'] is True)+1+10*int(clean)<=280, 'loss outside the horizon')
    status = ('passed' if t['strict20'] else 'failed') if eligible else ('never' if reached is None else 'late')
    check(t['endpoint_strict_loss'] is (None if reached is None else not clean), 'end loss mismatch')
    return dict(strict=clean,relaxed=loose,tolerant=weak,first_pass=first,touched=t['touch_first'] is not None,
                grasped=bool(grabs),regrasp=len(grabs)>1,ever_strict=reached is not None,
                other_run3=t['other_run3'],bystander_moved=displaced,nonminimal_effect=risk,
                with_regrasp=weak and len(grabs)>1,with_light_contact=weak and collision>0), status


def conditional(n,d):
    return {'n':d,'yes':n,'rate':None if d==0 else n/d}


def totals(events):
    outcomes = Counter({s:0 for s in ('never','late','failed','passed')})
    counts = Counter()
    lost = lost_after_hold = 0
    for flags,s in events:
        outcomes[s] += 1
        counts.update({k:int(v) for k,v in flags.items()})
        if not flags['strict']:
            lost += int(s!='never')
            lost_after_hold += int(s=='passed')
    passed = outcomes['passed']
    return dict(n=len(events),counts=dict(counts),opportunities=dict(outcomes),
                lost_by_end=conditional(lost,counts['ever_strict']),
                lost_after_pass=conditional(lost_after_hold,passed),
                passed_given_observed=conditional(passed,passed+outcomes['failed']))


def paired(pairs):
    bins = [0]*4
    for a,b in pairs:
        bins[2*int(a)+int(b)] += 1
    return dict(n=sum(bins),neither=bins[0],right_only=bins[1],left_only=bins[2],both=bins[3])


def residual(records):
    n = len(records)*160
    sq = []
    result = dict(ticks=n,values=n*6,peak=0.,changed_ticks=0,changed_values=0,signed_zero=0,
                  different_ends=0,different_states=0)
    times = {k:Counter() for k in ('first_numeric','first_wire','first_state')}
    for row in records:
        w,c = row['wire'],row['change']
        for k in ('changed_ticks','changed_values','signed_zero'):
            result[k] += w[k]
        result['different_ends'] += int(c['different_end'])
        result['different_states'] += c['different_states']
        result['peak'] = max(w['max_abs'],result['peak'])
        sq.append(w['squared'])
        for k,v in zip(times,(w['first'],w['first_wire'],c['first_state']),strict=True):
            check(v is None or type(v) is int and v in range(121,281), 'changed prefix')
            times[k]['none' if v is None else str(v)] += 1
        check(c['first_state'] is None or w['first'] is not None and w['first']<=c['first_state'], 'state precedes signal')
    result['rms'] = math.sqrt(math.fsum(sq)/result['values'])
    return dict(result,**{k:dict(v) for k,v in times.items()})


def recount(triples):
    check(triples and all(set(row)==set(MODES) for row in triples), 'incomplete alternatives')
    classified = {m:[rebuild(row[m]) for row in triples] for m in MODES}
    head = {m:totals(events) for m,events in classified.items()}
    vs = {}
    for m in MODES[1:]:
        joined = list(zip(classified['f32'],classified[m],strict=True))
        shared = [(s=='passed',t=='passed') for (_,s),(_,t) in joined
                  if s in ('passed','failed') and t in ('passed','failed')]
        changes = {k:paired((a[k],b[k]) for (a,_),(b,_) in joined) for k in head[m]['counts']}
        vs[m] = dict(paired=changes,common_followed=len(shared),strict20=paired(shared) if shared else None,
                     wire=residual([row[m] for row in triples]))
    return dict(by_mode=head,vs_original=vs)


# This reader needs only its own file, two static manifests and the eight compressed inputs.
# The externally published list commitment binds order as well as the contents of each batch.
PLAN = 'a62e0c0935c58987cfe63a0346d4e545fa19f2495dd9fe60d93d1b3333b1abb4'
MOTION = 'ee5a16cadc0738fef8f497e852e82870372887eb32eeac245b59f194ca1c6c21'
SEALED = 'b8dee5a322d63b94837589292520195dc8d1c6183fbe140094807b42515ecb98'


def canonical(obj):
    import json
    return json.dumps(obj,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def fingerprint(x):
    from hashlib import sha256
    return sha256(canonical(x)).hexdigest()


def parse(raw):
    import json
    def unique(items):
        obj = dict(items)
        check(len(obj)==len(items),'duplicate JSON key')
        return obj
    return json.loads(raw,object_pairs_hook=unique)


def complete(folder):
    import gzip
    names = ['control','pilot']+['shard%d'%k for k in range(6)]
    paths = [folder/(n+'.json.gz') for n in names]
    sources = [folder/'plan.json',folder/'tapes.json']
    check({f for f in folder.iterdir() if f.name.lower().endswith('.json.gz')}==set(paths) and
          all(p.is_file() and not p.is_symlink() for p in paths+sources),'missing, additional or indirect input')
    plan,commands = [parse(p.read_bytes()) for p in sources]
    check(fingerprint(plan)==PLAN and plan['tapes']==fingerprint(commands)==MOTION,'plan or command inventory')
    chunks = [parse(gzip.decompress(p.read_bytes())) for p in paths]
    check(fingerprint(list(map(fingerprint,chunks)))==SEALED,'batch content or order mismatch')
    check([len(x) for x in chunks]==[2,4,66,66,60,60,60,60],'wrong batch sizes')
    rows = [row for chunk in chunks for row in chunk]
    indexed = {(x['ticket']['slot'],x['ticket']['mode']):x for x in rows}
    check(len(indexed)==len(rows)==378,'duplicate ticket')
    motion = {r['slot']:r for r in commands}
    selected = set(range(136))-set(plan['excluded'])
    check(len(motion)==len(selected)==126 and set(motion)==selected and all((i^1) in selected for i in selected),
          'incomplete or missing pairs')
    by_source = {'tbd':[],'molmo':[]}
    seen = set()
    for start in plan['groups']:
        for parent in start['rows']:
            slot = parent['slot']
            src = parent['source']
            stream = motion[slot]
            check(src==stream['source']==('molmo' if slot%2 else 'tbd'),'wrong source')
            group = {}
            for m in MODES:
                row = indexed.pop((slot,m))
                key = (fingerprint(['identity-check-252',parent['physical']]) if m=='f32' else
                       fingerprint({'schema':'rua-suffix-actions-v1','goal':start['goal'],'reset':start['reset'],
                                    'commands':stream[m],'ticks':280}))
                check(key not in seen and row['ticket']=={'slot':slot,'mode':m,'plan':PLAN,'key':key,
                                                         'parent':parent['parent']},'misbound or repeated ticket')
                seen.add(key)
                record = row['physical']
                check(row['prefix']==stream['states'] and fingerprint(record)==row['replay'] and
                      record['commands_sha256']==stream['original' if m=='f32' else m] and
                      record['process']['terminal']['goal_maintained'] is record['endpoint']['predicates'][start['goal']],
                      'prefix, physical or command mismatch')
                if m=='f32':
                    check(row['wire'] is None and row['replay']==parent['physical'] and row['change']==
                          {'different_end':False,'first_state':None,'different_states':0},'changed original')
                else:
                    ref = group['f32']['physical']
                    check(key==parent['keys'][m] and record['pretrigger']==ref['pretrigger'] and
                          record['process']['close_segments']==ref['process']['close_segments'] and
                          (record['end']!=ref['end']) is row['change']['different_end'] and
                          (record['states_sha256']!=ref['states_sha256'])==(row['change']['different_states']!=0),
                          'changed trigger, closure pattern or invalid state evidence')
                group[m] = row
            by_source[src].append(group)
    check(not indexed and len(seen)==378 and all(len(v)==63 for v in by_source.values()),'missing alternative')
    return dict(schema='rua-fixed-transport-results-v1',plan=PLAN,tapes=MOTION,receipts=SEALED,
                original_starts=68,full_score=None,excluded_pairs=len(plan['excluded'])//2,
                paired_starts=len(plan['groups']),policy_calls=0,historical_controls=len(commands),
                quantized=len(rows)-len(commands),control_hz=plan['hz'],ticks=plan['horizon'],unchanged=plan['unchanged'],
                by_source={k:recount(v) for k,v in by_source.items()})


if __name__=='__main__':
    from pathlib import Path
    import sys
    folder = Path(__file__).resolve().parent
    result = complete(folder)
    if sys.argv[1:]==['--json']:
        print(canonical(result).decode())
    else:
        check(len(sys.argv)==1 and fingerprint(parse((folder/'card.json').read_bytes()))==fingerprint(result),
              'unexpected arguments or different published card')
        print('standalone verified',fingerprint(result))
