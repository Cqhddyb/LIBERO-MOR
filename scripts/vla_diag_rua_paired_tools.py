"""Paired decisions on identical frozen prompts. Neither model controls or sees the scoring key."""
from collections import Counter

if __package__:
    from . import vla_diag_rua_visual_tool as api
else:
    import vla_diag_rua_visual_tool as api


def contrast(refs,first,second):
    """Compare two sets of answers without selecting a menu or dropping ties."""
    prompts,lookup = api.design(refs)
    api.need(set(first)==set(second)==set(prompts),'incomplete paired input')
    api.need(all(r['order']==[1,-1] for r in refs),'different physical exchange')
    output = {}
    for kind in ('real','gray'):
        block = {}
        for name,menus in [('forward',('forward',)),('reversed',('reversed',)),('both',tuple(api.ALIASES))]:
            tally = {k:Counter(n=0,first_only=0,second_only=0,both=0,neither=0) for k in ('split','shared','eight')}
            def update(k,x,y):
                v = tally[k]
                v['n'] += 1
                v[('neither','second_only','first_only','both')[2*int(x)+int(y)]] += 1
            for start in range(0,len(refs),4):
                entire = [True,True]
                for r in refs[start:start+4]:
                    g = r['goal']
                    ok = [True,True]
                    for menu in menus:
                        for i,side in enumerate(r['order']):
                            key = lookup[r['slot'],g,menu,kind,i]
                            truth = api.swap.route(g,side)
                            for idx,answers in enumerate((first,second)):
                                ok[idx] &= api.decode(answers[key],menu)==truth
                    update('split' if g in api.swap.square.SPLIT else 'shared',*ok)
                    for idx in (0,1):
                        entire[idx] &= ok[idx]
                update('eight',*entire)
            block[name] = {k:dict(v) for k,v in tally.items()}
        output[kind] = block
    return output
