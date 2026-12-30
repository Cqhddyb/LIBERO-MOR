"""Rebuild the two-policy registration. No scores, trials, imports of simulators or grants."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-262-atlas-placement-inventory')]
import vla_diag_atlas_sorting_kit as kit
import inventory262 as past
from vla_diag_atlas_receipts import trial_key

RELEASE = '6a870fb241d33f09bed2bb5c92a2678842eb83dd5b9300bde2b3b5ac47178327'
INDEX = 'a4ac9182ecde5a5638e508e0784d597acbef5f6ea5201c8a478cf27adb37708a'
HISTORY = 'fda410c3c17d2d710606423850a68c086cc8922bb3428edd11ecdcb339541db2'
PARENT = 'ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821'
MODELS = ('molmo','tbd')
SCOPES = {'first':(0,2),'pilot_tail':(2,8),'remaining':(8,328)}
need, pin, encode = kit.need, kit.pin, kit.encode
PATH = HERE/'plan.json.gz'


def released():
    release = json.loads((kit.KIT/'release.json').read_bytes())
    need(pin(release)==RELEASE,'unknown release')
    summary,files,roster = kit.build(release['summary']['inputs']['cameras'],'full')
    need(pin(summary)==pin(release['summary']) and len(roster)==328 and
         kit.sha(files['index.json'])==INDEX==release['index_sha256']['full'],'different screen')
    return roster


def history(roster):
    card,design = past.build()
    need(pin(card)==pin(json.loads((past.HERE/'card.json').read_bytes()))==HISTORY and
         card['completed']['union']['requests']==1518 and len(design)==5904,'prior inventory')
    # Reject aliases in the whole design, not just previously successful trials.
    for field in ('scene_id','start_id','physical_sha256','bddl_sha256','request_id','scene_task_id'):
        fresh = {row['task'][field] for row in roster.values()}
        need(fresh.isdisjoint(r[field] for r in design),'overlap: '+field)
    prev = past.extra.roster()
    need(pin(prev)==PARENT,'wrong native profiles')
    old = set(past.plan245.inputs()[3])
    prior = defaultdict(dict)
    for row in prev['rows']:
        old.update(row['keys'].values())
        if row['layer']=='sorting':
            group = prior[row['semantic']]
            need(row['arena'] not in group,'multiple native controls on the same surface')
            group[row['arena']] = row['request']
    need(len(old)==1668 and len(prior)==82 and sum(map(len,prior.values()))==106,'wrong reference union')
    return prev['profiles'],prior,old


def bind(roster,profiles,claimed):
    need(set(profiles)==set(MODELS),'model list')
    seen = set(claimed)
    keys = {}
    for model,h in zip(MODELS,(10,12),strict=True):
        profile = profiles[model]
        identity = profile['identity']
        need(profile['horizon']==h and identity['reset_seed']==60500,'changed protocol')
        keys[model] = kit.entry.preview(roster,identity,seen)['keys']
        seen.update(keys[model].values())
    rows = []
    for request,entry in roster.items():
        t = entry['task']
        need((entry['control_hz'],entry['reset_ticks'],entry['action_ticks'])==(20,30,560) and
             entry['evidence']['request']==request and entry['evidence']['passed'] is True,'unqualified request')
        pair = {m:trial_key(t,profiles[m]['identity']) for m in MODELS}
        need(all(pair[m]==keys[m][request] for m in MODELS),'key mismatch')
        rows.append(dict(request=request,scene=t['scene_id'],start=t['start_id'],goal=t['goal'],arena=t['arena'],
                         semantic=t['semantic_id'],slot=entry['slot'],proof=pin(entry),keys=pair,expected=entry['expected']))
    return rows


def pairs(rows):
    need(len(rows)==328 and len({r['request'] for r in rows})==328 and
         len({r['keys'][m] for r in rows for m in MODELS})==656,'missing or duplicate identities')
    prev = -1
    seen = set()
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        need((a['goal'],b['goal'])==kit.tables.low.BRANCHES and a['slot']>prev and a['start'] not in seen and
             all(a[k]==b[k] for k in ('slot','arena','start','scene')) and a['semantic']!=b['semantic'] and
             all(a['expected'][k]==b['expected'][k] for k in ('trace','end','rgb','seed')) and
             a['expected']['bddl']!=b['expected']['bddl'],'wrong opposite or reset')
        seen.add(a['start'])
        prev = a['slot']
    need([r['slot'] for r in rows[:8:2]]==[0,1,2,3],'pilot drift')


def build():
    roster = released()
    profiles,prior,old = history(roster)
    rows = bind(roster,profiles,old)
    pairs(rows)
    surfaces = defaultdict(dict)
    for r in rows:
        group = surfaces[r['semantic']]
        need(r['arena'] not in group,'repeated surface')
        group[r['arena']] = r['request']
    need(set(prior)<=set(surfaces) and len(surfaces)==90,'wrong semantic overlap')
    matched = {goal:dict(low=prior.get(goal,{}),table=group) for goal,group in surfaces.items()}
    counts = dict(by_surface=Counter(r['arena'] for r in rows),
                  goals_by_lower_surfaces=Counter(str(len(v['low'])) for v in matched.values()),
                  goals_by_tables=Counter(str(len(v['table'])) for v in matched.values()),
                  matched_table_requests=sum(len(v['table']) for v in matched.values() if v['low']))
    return dict(schema='atlas-tabletop-policies-v1',kit=RELEASE,index=INDEX,history=HISTORY,parent=PARENT,
                prior_trials=pin(sorted(old)),profiles=profiles,control_hz=20,reset_ticks=30,action_ticks=560,
                rows=rows,groups=matched,counts=counts,parts={k:list(v) for k,v in SCOPES.items()},
                authorized=False,score=None)


if __name__=='__main__':
    plan = build()
    data = encode(plan)+b'\n'
    if sys.argv[1:]==['--freeze']:
        with PATH.open('xb') as out:
            out.write(gzip.compress(data,mtime=0))
    else:
        need(not sys.argv[1:],'unexpected arguments')
    need(gzip.decompress(PATH.read_bytes())==data,'plan drift')
    print(pin(plan),plan['counts'])
