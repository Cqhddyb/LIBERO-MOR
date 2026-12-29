"""Public boundary cases. No observation, action, simulator or model data."""


def clean():
    # A to the tray, then B to the same tray. The basket and mug are bystanders.
    empty = '0'*560
    flags = dict(ap='0'*270+'3'*290,ar=empty,bp='0'*530+'3'*30,br=empty)
    side = {k:dict(contact_ticks=0,max_mm=0,max_deg=0) for k in 'rx'}
    return dict(goal='ap-bp',ticks=560,measurement=dict(atoms=flags,fingers=dict.fromkeys('abprx',empty),
                                                        others=side,other_union=0))


def cases():
    rows = [clean() for _ in range(13)]
    m = [r['measurement'] for r in rows]
    m[1]['atoms']['bp'] = '0'*550+'2'+'3'*9
    m[2]['atoms']['ap'] = '0'*560
    m[3]['fingers']['a'] = '0'*559+'1'
    m[4]['fingers']['p'] = '0'*550+'2'+'0'*9
    m[5]['atoms']['bp'] = '0'*530+'3'*22+'1'+'3'*7
    m[6]['others']['x']['max_mm'] = 10.01
    m[7]['others']['r']['max_deg'] = 10.01
    for k in 'rx':
        m[8]['others'][k].update(contact_ticks=2,max_mm=10,max_deg=10)
    m[8]['other_union'] = 2
    m[9]['others']['r']['contact_ticks'] = 3
    m[9]['other_union'] = 3
    m[10]['atoms']['ap'] = '0'*280+'3'*280
    m[11]['atoms']['ap'] = '0'*270+'3'*10+'1'*280
    m[12]['atoms']['bp'] = '0'*530+'3'*20+'2'*10
    return rows+[dict(goal='ap-bp',ticks=t,measurement=None) for t in (280,559)]
