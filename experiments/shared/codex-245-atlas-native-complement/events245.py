"""Read existing records only. A control does not count as a policy result."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-226-atlas-two-bin-witness'),
                str(HERE.parent/'codex-222-atlas-pack-policies')]
import vla_diag_atlas_receiver_events as judge
from vla_diag_atlas_receiver_events import catalog as cat, need
import vla_diag_atlas_joint_coverage as native
import independent226 as sorting
import independent222 as pack
from independent222 import pin,read

ROSTER = {'pilot':'5f79de07f86d66cc6f9df9ce0de47029a34b771943c38df9de6197cef3306a6c',
          'full':'ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821'}
OLD = {'molmo':('codex-190-atlas-low-policy-panel','7fffe59554b9319d30d2402a66a714b6ae1bba03c775a741b6988ea1fc486505',
                '7346ea2ba41019086ab634938aab95b9a6d96fae1cabfa017583ef226ff5553b'),
       'tbd':('codex-191-atlas-low-second-policy','4d6c0dc8fc0bdea850843919683faed45ee0bf4d4a99f284e0bfdd9f8dc369c0',
              'c4f78953fbfe280e708e813895bdcf34b2540152ff0c02d7769c04bc6f840fb1')}
RECEIPTS = 'bd803b104cdac964c2738018d787c55295e1f3b24bb7d2626986c2d48a65230c'


def bindings(part,refs):
    doc = read(HERE/('pilot.json' if part=='pilot' else 'plan.json'))
    need(pin(doc)==ROSTER[part] and doc['part']==part and not doc['physical_authorized'] and
         doc['results'] is None,'unauthorized schedule')
    records = {}
    for job in doc['rows']:
        key = job['request']
        r = refs[key]
        bodies,wanted,side = judge.bind(r)
        m = r['task']
        need(key not in records and r['layer']==job['layer'] and job['goal']=='-'.join(wanted) and
             job['receivers']==r['objects'][2:4] and job['semantic']==m['semantic_id'] and
             job['expected']['bddl']==m['bddl_sha256'] and job['witness']==r['evidence']['witness'] and
             side=={bodies[4]},'changed request')
        records[key] = dict(goals=m['predicates'],by_body=sorted(side))
    need(len(records)==(4 if part=='pilot' else 190),'missing bindings')
    return dict(n=len(records),bindings=pin(records))


def sorting_controls(part,refs):
    plan = read(sorting.HERE/'plan.json')
    logs = read(sorting.HERE/'pilot.json')
    need(pin(plan)==sorting.ROSTER and pin(logs)==sorting.PILOT,'different control sample')
    if part=='full':
        logs += read(sorting.HERE/'rest.json.gz')
        need(pin(logs)==RECEIPTS,'changed sorting records')
    out = {}
    for i,row in enumerate(logs):
        job = plan['jobs'][i]
        key = job['request']
        check = sorting.count(i,job,row)
        # All 120 controls, including unsuccessful candidates. Never add an unpaired candidate to the kit.
        ref = dict(job,init=0,index=i,replay=row['replay'],witness=job['key'])
        record,_ = cat.compile_entry('sorting',ref)
        need(key not in out and (key not in refs or refs[key]==record),'different sorting assignments')
        got = judge.score(record,row['physical']['streams'])
        need(all(got[k]==check[k] and type(got[k]) is type(check[k]) for k in got if k!='local'),
             'sorting counter mismatch')
        for j,code in enumerate(job['goal'].split('-')):
            s = row['physical']['streams']
            ts = s['fingers'][record['objects'][j]+'_1']
            first,last,_ = pack.window(v=='3' and t=='0' for v,t in zip(s['atoms'][code],ts,strict=True))
            need([first,last]==[got['local'][k][j] for k in ('first','last')],'sorting local mismatch')
        out[key] = got
    n = len(out.keys()&refs.keys())
    need((len(out),n)==((4,4) if part=='pilot' else (120,106)),'sorting sample size')
    return dict(n=len(out),in_paired_catalog=n,events=pin(out))


def blocks(folder,prefix,card,part):
    for n in range(-1,0 if part=='pilot' else 6):
        rows = read(folder/(prefix+('pilot.json' if n<0 else f'shard{n}.json.gz')))
        need(pin(rows)==card['bindings'][str(n)],'changed archive')
        yield from rows


def shared_controls(part,refs,name):
    plan = pack.roster()
    # The original job IDs are sparse after the paired feasibility screen.
    jobs = {j['index']:j for j in plan['jobs']}
    need(len(jobs)==len(plan['jobs']),'duplicate packing ID')
    card = read(pack.HERE/('card_'+name+'.json'))
    need(pin(card)==OLD[name][2],'different shared receiver archive')
    out = {}
    for row in blocks(pack.HERE,name+'-',card,part):
        i = row['ticket']['index']
        job = jobs[i]
        check = pack.receipt(plan,name,i,row)
        key = job['request']
        r = refs[key]
        need(key not in out and job['index']==i and job['bddl']==r['task']['bddl_sha256'] and
             job['witness']==r['evidence']['witness'],'wrong shared request')
        streams = row['physical']['streams']
        got = judge.score(r,streams)
        old = check['flags']
        need(all(got[k] is old[k] for k in ('strict','tolerant','followed','other_run3')) and
             got['first_strict']==check['first'] and got['strict20'] is (old['strict20'] if old['followed'] else None)
             and got['lost'] is (old['strict_lost_by_end'] if old['ever_strict'] else None) and
             got['reversed_predicate'] is old['wrong_plate'] and sum(got['local']['last'])==check['targets'],
             'shared assignment mismatch')
        for j,code in enumerate(('ar','br')):
            mask = streams['fingers'][r['objects'][j]+'_1']
            yes = (x=='3' and y=='0' for x,y in zip(streams['atoms'][code],mask,strict=True))
            first,last,_ = pack.window(yes)
            need([first,last]==[got['local'][k][j] for k in ('first','last')],'shared local mismatch')
        out[key] = got
    need(len(out)==(2 if part=='pilot' else 74),'incomplete shared sample')
    return dict(n=len(out),events=pin(out))


def low_components(part,refs,name):
    data = native.source()
    schedule = data['panels'][name]['low']
    low = {r['key']:r for r in schedule['rows']}
    directory,fingerprint,_ = OLD[name]
    folder = HERE.parent/directory
    plan,card = read(folder/'plan.json'),read(folder/'card.json')
    need(pin(plan)==schedule['plan'] and pin(card)==fingerprint,'different low native sample')
    out = {}
    for row in blocks(folder,'',card,part):
        tag = row['ticket']
        i = tag['slot']
        if i%6<4:
            continue
        key = tag['key']
        ref = low[key]
        r = refs[ref['request']]
        result = row['result']
        expected = dict(slot=i,roster=schedule['plan'],profile=plan['profile'],key=plan['keys'][i],
                        proof=pin(plan['starts'][i//6]))
        linked = native.bind(r,'low',ref,data['profiles'][name])
        need(key not in out and pin(expected)==pin(tag) and row['exclusive_at_end'] is True and
             result['key']==key and r['task']['goal']==result['goal']==plan['goals'][i%6] and
             pin(result)==linked['raw'] and pin(result['physical'])==result['replay']==linked['replay'],
             'different low native evidence')
        obs = judge.packed_local(r,result['physical']['dual']['atoms'])
        need(pin(obs)==pin({k:ref[k] for k in ('first','last')}),'different packed local event')
        out[key] = obs
    need(len(out)==(2 if part=='pilot' else 80),'incomplete low sample')
    return dict(n=len(out),local=pin(out),independent_joint_score=None)


def audit(part):
    if part=='full':
        need(pin(audit('pilot'))==pin(read(HERE/'events-pilot.json')),'pilot check changed')
    refs = {r['task']['request_id']:r for r,_ in cat.catalog()[1] if r['layer'] in ('shared','sorting','low')}
    return dict(schema='atlas-receiver-audit-v1',part=part,plan=ROSTER[part],new_policy_calls=0,
                static=bindings(part,refs),sorting=sorting_controls(part,refs),
                shared={name:shared_controls(part,refs,name) for name in OLD},
                low_packed={name:low_components(part,refs,name) for name in OLD})


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('part',choices=('pilot','full'))
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    doc = audit(args.part)
    path = HERE/('events-'+args.part+'.json')
    if args.write:
        with path.open('xb') as stream:
            stream.write(cat.canonical(doc))
    need(pin(read(path))==pin(doc),'changed event checks')
    print(pin(doc),doc)
