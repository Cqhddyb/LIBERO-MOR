"""Evaluator-side binding and event scores for Atlas tabletop sorting, not a policy API.

Compile the actual surface. The only fields needed to score a trajectory are its
trusted task and the evaluator's complete per-tick streams. No motion order or
training provenance is inferred from contacts. Use the kit to check admissibility.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_atlas_table_sorting as tables
    from . import vla_diag_atlas_receiver_events as events
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_atlas_table_sorting as tables
    import vla_diag_atlas_receiver_events as events

ATOMS, N, W, need = events.ATOMS, events.N, events.WINDOW, events.need


def bind(task):
    """Use the full compiled request, never a short goal string or a proxy reset."""
    need(type(task) is dict and task.get('scene_id') in tables.SCENES and
         task.get('goal') in tables.low.BRANCHES,'not a tabletop sorting task')
    s = tables.SCENES[task['scene_id']]
    compiled,text = s.compile(0,task['goal'])
    bodies = tuple(map(tables.base.inst,s.objects))
    need(tables.base.canonical(compiled)==tables.base.canonical(task) and
         sha256(text.encode()).hexdigest()==task['bddl_sha256'] and
         task['predicates']==events.catalog.atoms(s.objects,task['goal']) and
         bodies[2:4]==('wooden_tray_1','basket_1'),'wrong scene, predicate or receiver')
    return bodies,tuple(task['goal'].split('-')),{bodies[-1]}


def score(task,streams):
    bodies,wanted,other = bind(task)
    need(type(streams) is dict and set(streams)=={'atoms','fingers','collateral'},'stream fields')
    a,f = streams['atoms'],streams['fingers']
    events._columns(a,ATOMS,3)
    events._columns(f,bodies,3)
    minor,ticks = events._impact(streams['collateral'],other,f)
    # Only one bystander. Its robot contacts include, but need not equal, finger contacts.
    impact = streams['collateral']
    need(impact['contact_ticks']==impact['by_body'][bodies[-1]]['contact_ticks'],'bystander contact union')
    goal = [all(a[k][t] in '13' for k in wanted) for t in range(N)]
    clean = ''.join('1' if ok and all(x[i]=='0' for x in f.values()) else '0' for i,ok in enumerate(goal))
    first,end = events._streak(clean)
    followed = first is not None and first+20<=N
    released = all(f[k].endswith('0'*W) for k in bodies[:2])
    return dict(strict=end,first_strict=first,followed=followed,
                strict20=clean[first:first+20]=='1'*20 if followed else None,
                lost=None if first is None else not end,
                tolerant=all(goal[-W:]) and released and minor,
                other_run3=any(i+1 in ticks and i+2 in ticks for i in ticks),
                supported=all(a[k].endswith('3'*W) for k in wanted),
                reversed_predicate=any(c in '13' for k in set(ATOMS)-set(wanted) for c in a[k][-W:]),
                local=events._local(wanted,a,[f[k] for k in bodies[:2]]))


def evaluate(entry,packet):
    """Entry must come from the evaluator's independently verified release."""
    task = entry['task']
    need(type(packet) is dict and set(packet)=={'request','streams'} and
         packet['request']==entry['evidence']['request']==task['request_id'] and entry['evidence']['passed'] is True
         and (entry['action_ticks'],entry['control_hz'],entry['reset_ticks'])==(N,20,30) and
         entry['expected']['bddl']==task['bddl_sha256'] and entry['expected']['seed']==task['seed'],
         'wrong request or unqualified reset')
    return dict(request=task['request_id'],events=score(task,packet['streams']))


if __name__=='__main__':
    import vla_diag_atlas_sorting_kit as kit
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request',required=True,help='registered request from the evaluator')
    parser.add_argument('packet',type=Path,help='JSON object: request and complete evaluator streams')
    args = parser.parse_args()
    release = json.loads((kit.KIT/'release.json').read_bytes())
    need(kit.pin(release)=='6a870fb241d33f09bed2bb5c92a2678842eb83dd5b9300bde2b3b5ac47178327','kit changed')
    summary,files,roster = kit.build(release['summary']['inputs']['cameras'],'full')
    need(kit.pin(summary)==kit.pin(release['summary']) and kit.sha(files['index.json'])==release['index_sha256']['full']
         and args.request in roster,'not in screened roster')
    packet = json.loads(args.packet.read_bytes(),object_pairs_hook=events._unique)
    print(json.dumps(evaluate(roster[args.request],packet),sort_keys=True,allow_nan=False))
