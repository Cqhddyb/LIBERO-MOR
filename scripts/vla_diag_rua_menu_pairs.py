"""Matched tool-order intervention for the two-object order probe. No simulator imports."""
from collections import Counter

if __package__:
    from . import vla_diag_rua_order_selector as order
else:
    import vla_diag_rua_order_selector as order

need = order.need
VERSION = 'visual-tool-menu-crossover-v1'


def prompt(i,j):
    lines = order.prompt(i,j).split('\n')
    need(len(lines)==5 and all(lines[n+2].startswith('{"first":"'+v+'"} = ')
         for n,v in enumerate(order.menu(i))), 'not the two supported tools')
    lines[2],lines[3] = lines[3],lines[2]
    return '\n'.join(lines)


def _totals(rows):
    def count(field,values):
        c = Counter(r[field] for r in rows)
        return {key:c[key] for key in values}
    return dict(n=len(rows), original=sum(r['original_ok'] for r in rows), reversed=sum(r['reversed_ok'] for r in rows),
                behavior=count('behavior',('first_both','last_both','near_both','far_both')),
                accuracy=count('accuracy',('both','neither','lost','gained')))


def score(gaps,original,reverse):
    """Compare the same semantic tools under swapped presentation, never recode by list index."""
    a,x = order.score(gaps,original)
    b,y = order.score(gaps,reverse)
    rows = []
    groups = {}
    for p,q in zip(x,y,strict=True):
        need(p['request']==q['request'] and p['target']==q['target'],'unpaired tool labels')
        i = p['index']
        u,v = p['value'],q['value']
        behavior = u+'_both' if u==v else ('first_both' if p['listed'] else 'last_both')
        accuracy = ('both' if q['correct'] else 'lost') if p['correct'] else ('gained' if q['correct'] else 'neither')
        row = {k:p[k] for k in ('request','index','requested','room','triple','side','target','menu')}
        row.update(original=u,reversed=v,original_ok=p['correct'],reversed_ok=q['correct'],
                   behavior=behavior,accuracy=accuracy)
        groups.setdefault(i,[]).append(row)
        rows.append(row)
    def each(key,value):
        return sum(all(r[key]==value for r in pair) for pair in groups.values())
    by = {k:{v:_totals([r for r in rows if r[k]==v]) for v in sorted({r[k] for r in rows})}
          for k in ('room','triple','side','target','menu')}
    starts = dict(n=len(groups),all_correct=each('accuracy','both'),all_wrong=each('accuracy','neither'),
                  all_first=each('behavior','first_both'),all_last=each('behavior','last_both'),
                  all_near=each('behavior','near_both'),all_far=each('behavior','far_both'))
    return dict(questions=_totals(rows),starts=starts,by=by,original_pairs=a['language_pairs'],
                reversed_pairs=b['language_pairs']),rows
