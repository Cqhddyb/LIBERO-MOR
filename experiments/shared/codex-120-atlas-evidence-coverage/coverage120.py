"""Offline Atlas inventory. Each layer keeps its original unit and its own evidence boundary."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-110-atlas-four-workspaces'))
import card110 as workspaces
import bank_audit as syntax
from bank_audit import HERE as SOURCE, bank, encode, need, sha
import clean_panel as smol
import dual_census as dual
import fixture_census as fixtures
import reset_census as reset

PINS = {
    'dual_census':'5a1bf3071f87526e8577cb62b24947092b072e68dbfc058afce6bd0a79ec47d5',
    'clean_panel':'2dcca430a1b91820dd8d5185d88de7becc65fff6eb17f5be6175ef354b9b31bf',
    'fixture_census':'0ed7b4d6089e4af0f2dac4c04ebc8c2b0ac7f43f9dc1be898876b1107929e3c4',
    'native_table':'d04a1b930b3fdfce0635bdec5faa3c291889cf2ac10bc9d5213c27f66b135b3e',
    'card':'cbd8e5271f4eec47c6da1378049e296ea2d8fd25eb498bd189bb8e54675c9f57',
}


def read(name):
    path = (workspaces.HERE if name=='card' else SOURCE)/(name+'.json')
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    need(name not in PINS or sha(raw)==PINS[name],'unregistered source: '+name)
    return json.loads(raw)


def unique(rows):
    rows = list(rows)
    need(len(set(rows))==len(rows),'duplicate request')
    return set(rows)


def counts(keys):
    """Keys are exact (graph, start, assignment) triplets, never strings or ranking rows."""
    keys = unique(keys)
    scenes,starts,tasks,semantics,singles,duals = (set() for _ in range(6))
    for scene,i,g in keys:
        graph = bank.SCENES[scene]
        starts.add(graph.start(i)['start_id'])
        scenes.add(scene)
        tasks.add((scene,g))
        info = graph.detail(g)
        semantics.add(info['semantic_id'])
        (singles if len(info['predicates'])==1 else duals).add(info['semantic_id'])
    return dict(workspaces=len({bank.SCENES[s].arena for s in scenes}),graphs=len(scenes),starts=len(starts),
                scene_tasks=len(tasks),semantics=len(semantics),single_semantics=len(singles),
                dual_semantics=len(duals),requests=len(keys))


def request_set(plan):
    return unique((r['scene_id'],r['init'],r['goal']) for r in plan['items'])


def policies():
    # Each original verifier checks independent replay digests, model bindings and schedule completeness.
    clean = read('clean_panel')
    spec,used,fresh = smol.inputs()
    need(smol.report(spec,used,fresh,clean['new_rows'])==clean,'SmolVLA panel drift')
    small = request_set(spec['plan'])
    base = workspaces.base
    tbd = read('native_table')
    need(base.recover(b''.join(encode(row)+b'\n' for row in tbd['rows']))==tbd,'TBD-VLA panel drift')
    first = request_set(base.locked()['plan'])
    receipt = workspaces.check()
    plan,_ = workspaces.dispatch()
    need(receipt==read('card') and receipt['complete'],'incomplete workspace panel')
    later = unique((r['scene'],r['init'],r['goal']) for r in plan['jobs'])
    reuse = unique((r['scene'],r['init'],r['goal']) for r in plan['jobs'] if r['reuse'])
    need(first & later == reuse and len(reuse)==receipt['reused'] and small==first, 'overlap mismatch')
    tbd_all = first | later
    union = small | tbd_all
    need(all(g in ('ap','ar','bp','br') for _,_,g in union),'unexpected dual policy result')
    return union,dict(smol=counts(small),tbd_original=counts(first),tbd_four_workspaces=counts(later),
                      tbd_reused=len(reuse),tbd=counts(tbd_all),both_models=counts(small & tbd_all),
                      either_model=counts(union),unique_model_requests=len(small)+len(tbd_all),
                      replay_receipts=len(small)+len(tbd_all))


def starts(index):
    return unique((s,i) for s,ids in index.items() for i in ids)


def graph_rows(attempts,hits,screened,policy_keys):
    need(hits<=attempts,'unknown witness')
    result = []
    for s,graph in bank.SCENES.items():
        i = min(screened[s])
        expected = {(s,i,g) for g in dual.w.BRANCHES}
        need(expected<=attempts,'missing opposing control')
        seen = [g for g in dual.w.BRANCHES if (s,i,g) in hits]
        prior = sorted(g for scene,j,g in policy_keys if (scene,j)==(s,i))
        result.append(dict(scene=s,init=i,workspace=graph.arena,controls_passed=seen,
                           paired=len(seen)==2,native_single_goals=prior))
    need(len(attempts)==2*len(result),'unmatched control')
    return result


def build():
    original = reset.prior()
    candidate = syntax.audit(bank.rows())
    need(candidate==read('candidate') and original['parsed']==candidate['requests'],'parser drift')
    # dual.schedule recursively revalidates the sightline ledger and reset census, including both pilots.
    plan = dual.schedule()
    evidence = read('dual_census')
    need(dual.report(evidence['rows'],plan)==evidence,'dual witness mismatch')
    controls = unique((j['scene'],j['init'],g) for j,g in plan[3])
    hits = unique(tuple(row) for row in evidence['summary']['witnesses'])
    accepted = starts(read('census')['summary']['eligible_reset_indices'])
    screen = read('sightlines')['summary']['screened_indices']
    visible = starts(screen)
    all_keys = unique((s,i,g) for s in bank.SCENES for i in range(len(bank.LAYOUTS)) for g in bank.ASSIGNMENTS)
    native,policy = policies()
    need(visible<=accepted and (controls|native)<=all_keys and all((s,i) in visible for s,i,g in (controls|native)),
         'outside screened roster')
    graphs = graph_rows(controls,hits,screen,native)
    paired = {(r['scene'],r['init'],g) for r in graphs if r['paired'] for g in dual.w.BRANCHES}
    prior_graphs = {s for s,i,g in native}
    new_graphs = {k for k in paired if k[0] not in prior_graphs}
    by_room = {}
    for room in bank.ARENAS:
        group = [r for r in graphs if r['workspace']==room]
        by_room[room] = dict(graphs=len(group),paired=sum(r['paired'] for r in group),
                             paired_new=sum(r['paired'] and not r['native_single_goals'] for r in group),
                             native_at_control_start=sum(bool(r['native_single_goals']) for r in group))
    fixture = read('fixture_census')
    need(fixtures.report(*fixtures.inputs(),fixture['new_rows'])==fixture,'fixture stage drift')
    card = dict(protocol='atlas-transfer-evidence-120-v1',candidate=counts(all_keys),parsed=original['parsed'],
                manifest=candidate['manifest_sha256'],
                reset=dict(attempted=candidate['matched_starts'],accepted=len(accepted),screened=len(visible),
                           graphs=len({s for s,i in visible})),
                dual_control=dict(attempts=counts(controls),passed=counts(hits),both=counts(paired),
                                  paired_on_native_graphs=counts(paired-new_graphs),paired_on_new_graphs=counts(new_graphs),
                                  first_failed=evidence['summary']['first_missing_check'],
                                  replay_receipts=evidence['summary']['replays']),
                room_breakdown=by_room,clean_native=policy,
                fixtures_separate=dict(candidate=read('articulation')['bank'],reset=fixture['summary']),
                graph_digest=sha(encode(graphs)+b'\n'),new_episodes=0)
    return card,graphs


def check(export=False):
    card,graphs = build()
    for filename,doc in [('graphs.json',graphs),('coverage.json',card)]:
        p = HERE/filename
        expected = encode(doc)+b'\n'
        if export:
            with p.open('xb') as out:
                out.write(expected)
        need(p.read_bytes().replace(b'\r\n',b'\n')==expected,'publication mismatch: '+filename)
    return card


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',action='store_true')
    c = check(ap.parse_args().export)
    print('120 | candidate',c['candidate'],'| reset',c['reset'])
    print('privileged both',c['dual_control']['both'],'| on previously untested graphs',c['dual_control']['paired_on_new_graphs'])
    print('clean native',c['clean_native']['either_model'],'| common',c['clean_native']['both_models'])
    print('fixture resets (separate)',c['fixtures_separate']['reset']['eligible'])
