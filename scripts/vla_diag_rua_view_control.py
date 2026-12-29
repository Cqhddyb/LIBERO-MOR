"""Cross-layout skill selection with real or gray front and wrist inputs, never removing an image slot."""
from collections import Counter

if __package__:
    from . import vla_diag_rua_visual_tool as api
else:
    import vla_diag_rua_visual_tool as api

VIEWS = ('both','front','wrist','neither')


def partial(images,kept):
    api.need(type(kept) is int and kept in (0,1) and len(images)==len(set(images))==2 and api.GRAY not in images,
             'need two distinct camera inputs')
    return [v if i==kept else api.GRAY for i,v in enumerate(images)]


def key(text,images,view):
    api.need(view in VIEWS,'unknown view')
    if view=='neither':
        pair = [api.GRAY]*2
    elif view=='both':
        pair = images
    else:
        pair = partial(images,('front','wrist').index(view))
    return api.question(text,pair)


def transitions(x,y,target):
    return dict(gains=int(y==target and x!=target),losses=int(x==target and y!=target),
                invalid_either=int('INVALID' in (x,y)),
                changed_valid=int('INVALID' not in (x,y) and x!=y),same_valid=int(x==y!='INVALID'))


def analyze(refs,answers):
    inputs,_ = api.design(refs)
    required = {key(q['text'],q['images'],v) for q in inputs.values() if q['images'][0]!=api.GRAY for v in VIEWS}
    api.need(set(answers)==required,'missing or unexpected answers')
    output = {}
    for menu in api.ALIASES:
        panels = {}
        for view in VIEWS:
            cases,orders = [],[]
            single = Counter()
            pairs = {k:Counter(both=0,baseline_only=0,current_only=0,neither=0) for k in ('split','shared')}
            for start in range(0,len(refs),4):
                decisions = {}
                orders.append(refs[start]['order'])
                for r in refs[start:start+4]:
                    g = r['goal']
                    prompt = api.text(r['instruction'],menu)
                    tools,prior,truth = [],[],[]
                    for side,images in zip(r['order'],r['rgb'],strict=True):
                        truth.append(api.swap.route(g,side))
                        prior.append(api.decode(answers[key(prompt,images,'both')],menu))
                        tools.append(api.decode(answers[key(prompt,images,view)],menu))
                        single.update(transitions(prior[-1],tools[-1],truth[-1]))
                    decisions[g] = tools
                    group = 'split' if g in api.swap.square.SPLIT else 'shared'
                    pair = ('neither','current_only','baseline_only','both')[2*int(prior==truth)+int(tools==truth)]
                    pairs[group][pair] += 1
                cases.append(decisions)
            s = api.swap.score(orders,cases)
            api.need(single['changed_valid']+single['same_valid']+single['invalid_either']==s['opportunities'] and
                     all(s['by_goal'][k]['both']==m['both']+m['current_only'] for k,m in pairs.items()),'pair drift')
            panels[view] = dict(s,vs_both=dict(single=dict(single),pairs={k:dict(v) for k,v in pairs.items()}))
        output[menu] = panels
    return output
