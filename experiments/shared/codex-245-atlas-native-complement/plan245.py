"""Freeze only previously unregistered two-direction native inputs. No execution permission."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-244-atlas-joint-breadth')]
import card244 as prior
from card244 import CAT,need,native,pin,read
from audit236 import audit231

PRIOR = '21988d30cb598b108142f0fb7fd655c77f281db89f66bfdd04af89f0e7eb7bd7'
GATES = {
    'low':('codex-187-atlas-low-workspaces','18b936b1a0aa295ae983121bbc63f878f4bb9da3762a49fe5954c3a2aed36190',
           '846651bda254518fe25892c9ff6b4da433aab6b41ed5014de024f2b37107c9ec'),
    'sorting':('codex-224-atlas-two-bins','f6c700baf8eaaf7cee9dc0b27bf0b353b205068d4518dbfb5ebaa89ff9516902',
               '9ed328a3ee0f76526642ae57b8011b09e6111c5810b9ba73f02fa3624e4c2dee')}


@lru_cache(None)
def archive(layer):
    name,cpu_pin,egl_pin = GATES[layer]
    folder = HERE.parent/name
    jobs = read(folder/'plan.json')
    cpu,egl = [read(folder/(k+'.json.gz')) for k in ('cpu','egl')]
    need(pin(cpu)==cpu_pin==egl['parent'] and pin(egl)==egl_pin and pin(jobs)==cpu['plan']==egl['plan'] and
         cpu['policy_calls']==egl['policy_calls']==0,'different admission records')
    def index(d):
        by_start = {}
        for row in d['rows']:
            t = row if layer=='low' else row['ticket']
            slot = t['slot']
            if slot in d['passed']:
                start = t['start']
                need(start==jobs['jobs'][slot]['start_id'] and start not in by_start,'wrong camera start')
                by_start[start] = row
        need(len(by_start)==len(d['passed']),'missing screened start')
        return by_start
    return jobs['jobs'],index(cpu),index(egl)


def check_views(record,cpu,egl):
    task = record['task']
    first = None
    need(len(cpu['branches'])==len(egl['branches'])==2,'missing opposite assignment')
    for a,b in zip(cpu['branches'],egl['branches'],strict=True):
        state = a['state']
        need(all(state[k]==b[k]==record['evidence'][k] for k in ('trace','end')) and b['passed'] is True and
             b['samples']==0 and set(b['rgb'])==set(prior.gate.CAMERAS) and len(set(b['rgb'].values()))==2,
             'unmatched reset or camera evidence')
        if first is None:
            first = b['rgb']
        need(first==b['rgb'],'camera differs across directions')
    idx = CAT.BRANCHES.index(task['goal'])
    if record['layer']=='sorting':
        for row in (cpu,egl):
            task_ref = row['ticket']['tasks'][idx]
            need(task_ref=={k:task[k] for k in ('request_id','bddl_sha256','semantic_id')},'wrong camera binding')
    return dict(bddl=task['bddl_sha256'],seed=task['seed'],rgb=first,
                **{k:record['evidence'][k] for k in ('trace','end')})


def branch(entry,text,ref,profiles,seen):
    layer,m = entry['layer'],entry['task']
    need(layer in GATES and m['goal'] in CAT.BRANCHES,'unexpected branch')
    audit231.inspect(entry,text,ref)
    jobs,cpus,egls = archive(layer)
    start = m['start_id']
    cpu,egl = cpus[start],egls[start]
    ticket = egl if layer=='low' else egl['ticket']
    job = jobs[ticket['slot']]
    need(job['seed']==m['seed'] and job['scene']==m['scene_id'] and
         (cpu if layer=='low' else cpu['ticket'])['slot']==ticket['slot'],'wrong slot')
    expected = check_views(entry,cpu,egl)
    if start in seen:
        need(layer=='low' and all(seen[start][k]==expected[k] for k in ('trace','end','rgb','seed')),
             'old start has different observations')
    objects = entry['objects']
    need((objects[2]=='plate' and layer=='low') or (objects[2:4]==['wooden_tray','basket'] and layer=='sorting'),
         'cannot infer the receiver from an atom code')
    need(m['predicates']==CAT.atoms(objects,m['goal']),'wrong predicate')
    keys = {name:native.trial_key(m,profile['identity']) for name,profile in profiles.items()}
    return dict(layer=layer,slot=ticket['slot'],arena=m['arena'],scene=m['scene_id'],start=start,
                request=m['request_id'],goal=m['goal'],semantic=m['semantic_id'],expected=expected,
                witness=entry['evidence']['witness'],receivers=objects[2:4],keys=keys,previous_start=start in seen)


def validate(rows,forbidden):
    for field in ('request','witness'):
        need(len({r[field] for r in rows})==len(rows),'duplicate '+field)
    keys = [r['keys'][p] for r in rows for p in native.POLICIES]
    need(len(keys)==len(set(keys)) and not set(keys)&forbidden,'previously registered or repeated trial')
    seen = set()
    for left,right in zip(rows[::2],rows[1::2],strict=True):
        need((left['goal'],right['goal'])==CAT.BRANCHES and left['start'] not in seen and
             all(left[k]==right[k] for k in ('start','scene','arena','layer','slot','receivers','previous_start')) and
             all(left['expected'][k]==right['expected'][k] for k in ('seed','rgb','trace','end')) and
             left['expected']['bddl']!=right['expected']['bddl'] and left['semantic']!=right['semantic'],
             'missing or changed opposite direction')
        seen.add(left['start'])


@lru_cache(None)
def inputs():
    need(pin(prior.audit('full')[0])==PRIOR,'different completed union')
    active = prior.selected('full')
    done = {r['task']['request_id'] for r,_ in active}
    seen = {r['task']['start_id']:r['expected'] for r,_ in active}
    data = native.source()
    profiles = data['profiles']
    registered = native.select(data,'full')
    old = {r['key'] for ledger in registered.values() for _,r in ledger.values()}
    need(len(old)==968 and all(by_request.keys()==done for by_request in registered.values()),'incomplete old keys')
    for name,profile in profiles.items():
        earlier = read(prior.HERE.parent/('codex-190-atlas-low-policy-panel' if name=='molmo' else
                                          'codex-191-atlas-low-second-policy')/'plan.json')
        need(pin(earlier)==profile['prior'],'changed low-workspace schedule')
        old.update(earlier['keys'])
    entries = CAT.catalog()[1]
    ledger = native.join(data,entries,'full',native_only=True)
    missing = {k:[] for k in GATES}
    excluded = []
    for item,case in zip(ledger,entries,strict=True):
        status = {r['status'] for r in item['results'].values()}
        if item['request'] in done:
            need(not status&{'no_registration','camera_excluded'},'inconsistent evidence')
        elif status=={'no_registration'}:
            missing[item['layer']].append(case)
        else:
            need(status=={'camera_excluded'} and item['layer']=='original','unaccounted request')
            excluded.append(item['request'])
    need(len(excluded)==6 and len(missing['low'])==84 and len(missing['sorting'])==106,'wrong complement')
    return missing,seen,profiles,old,excluded,{r['task']['semantic_id'] for r,_ in active}


def schedule(part):
    need(part in ('pilot','full'),'unknown scope')
    if part=='full':
        need(pin(schedule('pilot'))==pin(read(HERE/'pilot.json')),'pilot changed')
    missing,seen,profiles,old,excluded,semantics = inputs()
    refs = {r['request']:r for layer,items in CAT.sources().items() if layer in GATES for r in items}
    rows = []
    for layer in GATES:
        selected = missing[layer][:2] if part=='pilot' else missing[layer]
        for entry,text in selected:
            rows.append(branch(entry,text,refs[entry['task']['request_id']],profiles,seen))
    validate(rows,old)
    stats = {}
    for k in GATES:
        cases = [r for r in rows if r['layer']==k]
        goals = {r['semantic'] for r in cases}
        stats[k] = dict(requests=len(cases),starts=len(cases)//2,prior_starts=sum(r['previous_start'] for r in cases)//2,
                        distinct_goals=len(goals),additional_goals=len(goals-semantics),
                        by_surface=Counter(r['arena'] for r in cases))
    return dict(schema='atlas-native-complement-v1',part=part,coverage=PRIOR,catalog=CAT.PIN,
                camera_sources={k:list(v[1:]) for k,v in GATES.items()},excluded=excluded,profiles=profiles,
                hz=20,ticks=560,summary=stats,rows=rows,physical_authorized=False,results=None)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('part',choices=('pilot','full'))
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    data = schedule(args.part)
    out = HERE/('pilot.json' if args.part=='pilot' else 'plan.json')
    if args.write:
        with out.open('xb') as f:
            f.write(CAT.canonical(data))
    need(pin(data)==pin(read(out)),'unsealed roster')
    print(args.part,pin(data),data['summary'])
