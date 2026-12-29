"""Single-variable judge tests. These are contract fixtures, never robot episodes."""
from copy import deepcopy


def controls():
    base = dict(initial='ar',final='ap',selected='bp',report='FAILED',ticks=280,horizon=280,
                end=dict(windows={'ap':'3'*10,'ar':'0'*10,'bp':'0'*10,'br':'0'*10},
                         finger_ticks=dict.fromkeys('abprx',0),other_union=0,
                         others={role:dict(contact_ticks=0,max_mm=0,max_deg=0) for role in 'brx'}))
    yes = (True,True,True)
    no = (False,False,False)
    yield 'reference',base,yes
    for name,change in [('claim',dict(report='DONE')),('absent',dict(report=None)),
                        ('direct',dict(selected=None)),('delegate',dict(selected='ap')),
                        ('same_instruction',dict(initial='ap'))]:
        yield name,dict(base,**change),yes
    # The previous request is now achieved but the effective one is not.
    wrong = deepcopy(base)
    wrong['end']['windows'].update(ap='0'*10,ar='3'*10)
    yield 'stale_goal',wrong,no
    yield 'false_done',dict(wrong,report='DONE'),no
    for i in range(10):
        for digit in '12':
            r = deepcopy(base)
            r['end']['windows']['ap'] = '3'*i+digit+'3'*(9-i)
            yield 'window-'+digit+'-'+str(i),r,(digit=='1',digit=='1',False)
    for role in 'apx':
        r = deepcopy(base)
        e = r['end']
        e['finger_ticks'][role] = 1
        if role=='x':
            e['other_union'] = e['others']['x']['contact_ticks'] = 1
        yield 'touch-'+role,r,(False,role!='a',True)
    for key in ('max_mm','max_deg'):
        for magnitude in (10,10.0001):
            r = deepcopy(base)
            r['end']['others']['b'][key] = magnitude
            yield key+'-'+str(magnitude),r,(True,magnitude==10,True)
    # Identical per-body counts, but overlapping vs non-overlapping robot hits.
    for n in (2,3):
        r = deepcopy(base)
        e = r['end']
        e['others']['b']['contact_ticks'] = 2
        e['others']['r']['contact_ticks'] = 1
        e['other_union'] = n
        yield 'union-'+str(n),r,(True,n==2,True)
    for ticks in (0,279):
        yield 'cut-'+str(ticks),dict(base,ticks=ticks,end=None,report=None),(None,None,None)
