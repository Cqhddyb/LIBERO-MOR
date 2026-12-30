"""Check each intention with bitsets and a separate event detector, not just table totals."""

def independent(rows,tab):
    all_ticks = (1<<840)-1
    def mask(seq,alphabet):
        return int(''.join('1' if v in alphabet else '0' for v in reversed(seq)),2)
    def block(t):
        return 1023<<(t-10)
    for r in rows:
        d,t = r['physical'],r['ticket']
        s = d['streams']
        _,_,a,b = t['scene'].split('--')
        x,y,z = [mask(s['fingers'][k+'_1'],'123') for k in (a,b,'white_yellow_mug')]
        free = all_ticks
        for v in s['fingers'].values():
            free &= mask(v,'0')
        checks = {key:mask(v,'13') for key,v in s['atoms'].items()}
        for g,opp,second in [('ap-br','ar','bp'),('ar-bp','ap','br')]:
            target,other = g.split('-')
            yes,no = (free & checks[k] & block(280)==block(280) for k in (target,opp))
            start = {(True,False):'ready',(False,True):'wrong_bin',(True,True):'ambiguous',
                     (False,False):'unconfirmed'}[yes,no]
            ok = checks[target]&checks[other]
            stable = good = ok&free
            for i in range(1,10):
                stable &= good<<i
            first = (stable&-stable).bit_length() or None
            held = None if first is None or first>820 else (good>>first)&0xfffff==0xfffff
            end = block(840)
            passed = stable.bit_length()==840
            direct = all(mask(s['atoms'][k],'3')&end==end for k in (target,other))
            conflict = bool((checks[opp]|checks[second])&end)
            independent_lift = all(event[2] is not None for i,event in enumerate(d['events'])
                                   if i!=1 or t['arm'] not in ('keep','reroute_b'))
            wanted = dict(start=start,a560=free&checks[target]&block(560)==block(560),
                          a840=free&checks[target]&end==end,b840=free&checks[other]&end==end,
                          first_strict=first,strict=passed,strict20=held,lost=None if not first else not passed,
                          other_run3=bool(z&(z>>1)&(z>>2)),supported=direct,opposite=conflict,
                          low_impact=(ok&~(x|y)&end)==end and s['collateral']['minimal_effect'],
                          witnessed=passed and direct and not conflict and independent_lift)
            got = tab[t['slot'],g,t['branch']][t['arm']]
            if wanted!={k:got[k] for k in wanted}:
                raise ValueError('independent predicate, contact or witness mismatch')
