"""Ten historical native policies. Preserves NC and Pace track identities."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-342-pace-displacement')]
import vla_diag_policy_selection as choice
import vla_diag_core_overlap as core
import recount342 as r
from vla_diag_policy_selection import need


def build():
    episodes = core.manifest()
    core.index(episodes)
    timetable = r.paired_matrix.build_matrix()['rows']
    lookup = {e['episode_id']:e for e in episodes}
    for e,row in zip(episodes,timetable,strict=True):
        base = lookup[row['paired_clean_id']]
        need(row['episode_id']==e['episode_id'] and base['probe']=='s0' and
             all(base[k]==e[k] for k in ('pair_group_id','task_uid','seed','suite','init_index')),'broken anchor')
    original = r.bound(r.TEN/'ledger.json',r.LEDGER)
    need(original==r.bound(r.RELEASE/'ledger.json',r.LEDGER),'different releases')
    summary = r.native.verify(r.TEN)
    pace = r.joint.schedule()[0]
    need(r.native.specs()==(episodes,pace) and summary['core_n']==5255 and summary['pace_n']==1560,'native scope')
    contracts = r.native.contracts()['models']
    policies,sources,lock,live = {},{},{},{}
    for mid in (*r.native.BASE,*r.native.SHARDS):
        z = original['models'][mid]
        card = r.load(r.RELEASE/f'diagnostic_card_{mid}.json')
        need(z['card_sha256']==card['card_sha256']==r.native.dc.canonical_json_sha256(
             {k:v for k,v in card.items() if k!='card_sha256'}) and card['model_id']==mid,'wrong card')
        bits = z['core']
        need(set(bits)<=set('01-'),'bad label')
        records = [(e['episode_id'],b=='1') for e,b in zip(episodes,bits,strict=True) if b!='-']
        info = core.analyze(records,contracts[mid],card['card_sha256'])
        sources[mid] = info['source_card']
        policies[mid] = choice.project(episodes,records,set(info['nc']))
        for track,out in ((r.LOCK,lock),(r.LIVE,live)):
            values = z['tracks'][track]
            need(set(values)<=set('01'),'invalid time track')
            totals = Counter()
            for e,b in zip(pace,values,strict=True):
                totals[e['task_uid']] += int(b)
            out[mid] = dict(totals)
        ref = summary['pace_paired'][mid]
        need((sum(lock[mid].values()),sum(live[mid].values()))==(ref['lockstep'],ref['realtime']),'timing audit')
    return dict(choice.analyze(episodes,policies,sources,(Counter(e['task_uid'] for e in pace),lock,live)),
                manifest=r.joint.IDENTITY,ledger=r.LEDGER)


def check():
    report = build()
    need((HERE/'folds.json').read_bytes().replace(b'\r\n',b'\n')==r.encode(report)+b'\n','different folds')
    return report


if __name__=='__main__':
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--new',action='store_true')
    args = arg.parse_args()
    if args.new:
        result = build()
        with (HERE/'folds.json').open('xb') as out:
            out.write(r.encode(result)+b'\n')
    else:
        result = check()
    print(choice.text(result))
    print('canonical',r.pin(result))
