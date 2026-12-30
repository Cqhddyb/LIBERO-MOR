"""Score only the chosen tool on each exact hand-back; never pick a tool using its result."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import exam296 as x
from exam296 import h,require

OUTCOMES = ('strict','witnessed','low_impact')
PAIR = ('first_ok','second_ok','action_ok','strict','witnessed','low_impact','correct_witnessed')


def decision(goal,initial,panel,choice):
    require(set(panel)==set(h.base.ARMS) and len({r['start'] for r in panel.values()})==1,'unmatched recovery arms')
    state = panel['keep']['start']
    require(state in h.judge.STATES,'unknown initial delivery')
    branch = h.route(initial,choice)[0] if choice is not None else None
    right = state in ('ready','wrong_bin')
    a = right and choice is not None and choice[0]==(state=='wrong_bin')
    b = choice is not None and choice[1]==goal[-1]
    result = dict(invalid=branch is None,ready=state=='ready',wrong=state=='wrong_bin',unresolved=not right,
                  retry=choice is not None and choice[0],first_ok=a,second_ok=b,action_ok=a and b,
                  retry_on_ready=state=='ready' and choice is not None and choice[0])
    for m in OUTCOMES:
        hit = branch is not None and panel[branch][m]
        before = panel['keep'][m]
        after = panel['both'][m]
        rescue = state=='wrong_bin' and not before and after
        result.update({m:hit,'available_'+m:any(v[m] for v in panel.values()),'gain_'+m:hit and not before,
                       'loss_'+m:before and not hit,'invalid_loss_'+m:before and branch is None,
                       'retry_loss_'+m:before and result['retry'] and not hit,'repair_only_'+m:rescue,
                       'captured_'+m:rescue and branch=='both' and hit})
    result['correct_witnessed'] = result['action_ok'] and result['witnessed']
    return result


def paired(done,intents):
    hits = {k for k in intents if all((*k,branch) in done for branch in h.base.GOALS)}
    full = {s for s,_ in intents if all((s,g) in hits for g in h.base.GOALS)}
    return dict(placements=len(done),paired=len(hits),both_instructions=len(full))


def score(phase,answers,selected=None):
    spec,lookup = x.panels()[phase]
    require(set(answers)=={q['key'] for q in spec['requests']},'incomplete decisions')
    _,_,grid = x.controls()[1][phase]
    intents = {(s,g) for s,g,_ in grid}
    require(len(intents)*2==len(grid),'unpaired first placements')
    if selected is not None:
        require(set(selected)==intents and all(v in (*h.base.GOALS,'ap-bp','ar-br','INVALID')
                                              for v in selected.values()),'wrong selected dispatch')
    def total(records):
        fields = next(iter(records.values())).keys()
        return {k:sum(q[k] for q in records.values()) for k in fields}
    by_view = {}
    for age in x.VIEWS:
        groups = []
        out = []
        for menu in range(4):
            records = {}
            for (s,g,b),arms in grid.items():
                reply = answers[lookup[s,g,b,menu,age]]
                records[s,g,b] = decision(g,b,arms,h.decode(reply,menu))
            group = {k:{key for key,q in records.items() if q[k]} for k in PAIR}
            groups.append(group)
            block = dict(rotation=menu,n=len(records),forced=total(records),
                         pairs={k:paired(v,intents) for k,v in group.items()})
            if selected is not None:
                observed = {k:v for k,v in records.items() if selected[k[:2]]==k[2]}
                missing = sum(v=='INVALID' for v in selected.values())
                shared = sum(v in ('ap-bp','ar-br') for v in selected.values())
                require(len(observed)+missing+shared==len(intents),'dropped request')
                block['selected_forward'] = dict(n=len(intents),observed=len(observed),no_dispatch=missing,
                    shared_unmeasured=shared,counts=total(observed) if observed else None)
            out.append(block)
        common = {k:paired(set.intersection(*(g[k] for g in groups)),intents) for k in PAIR}
        by_view[age] = dict(menus=out,all_rotations=common)
    return dict(phase=phase,instructions=len(intents),starts=len(intents)//2,views=by_view)


def reference(phase):
    """No peer calls. Constant letter vs instruction-only vs privileged visual control."""
    spec,lookup = x.panels()[phase]
    _,_,grid = x.controls()[1][phase]
    same = {q['key']:'A' for q in spec['requests']}
    language,positive = {},{}
    for (s,g,b,m,age),key in lookup.items():
        # Text-only reads the second noun's destination. The privileged fixture gets the true state
        # on the hand-back view only, never on the duplicated reset input. Neither sees the endpoint.
        text_only = h.LETTERS[h.MENUS[m].index((False,g[-1]))]
        require(language.setdefault(key,text_only)==text_only,'nonidentical text-only answer')
        flip = age=='fresh' and grid[s,g,b]['keep']['start']=='wrong_bin'
        reply = h.LETTERS[h.MENUS[m].index((flip,g[-1]))]
        require(positive.setdefault(key,reply)==reply,'inconsistent hypothetical responder')
    return {label:score(phase,doc) for label,doc in [('constant_A',same),('wait_and_follow_text',language),
                                                    ('privileged_state',positive)]}


if __name__=='__main__':
    require(sys.argv[1:]==['controls'],'controls only')
    out = {phase:reference(phase) for phase in x.PHASES}
    if (HERE/'controls.json').is_file():
        require(x.pin(out)==x.pin(x.read(HERE/'controls.json')),'fixture results changed')
    print(x.dump(out).decode())
