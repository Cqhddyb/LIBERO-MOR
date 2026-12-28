"""Reconstruct both decision tables from public anonymized receipts, without a simulator or model."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def verify(directory):
    index = json.loads((directory/'checksums.json').read_bytes())
    actual = {p.relative_to(directory).as_posix():sha256(p.read_bytes()).hexdigest()
              for p in directory.rglob('*') if p.is_file() and p!=directory/'checksums.json'}
    if actual!=index:
        raise ValueError('unexpected package contents')
    sys.path[:0] = [str(directory/'codex-243-rua-matched-supervisors'),str(directory/'scripts')]
    import recount243 as other
    from recount243 import large, base, get, need, pin
    import vla_diag_rua_matched_choices as matching
    result = other.audit()
    left = base.previous()
    for f in ('pilot.json','rest.json.gz'):
        base.add(left,get(base.HERE/f))
    right,_,packets,_ = large.bank('rest')
    origin = directory/'codex-201-rua-outcome-blind-holds'
    anchors,screen = get(origin/'plan.json')['anchors'],get(origin/'screened.json')
    for group in ('screened','outside_prior'):
        manifest = dict(schema=matching.panel.panel.UNLABELLED,returns=[])
        for i,r in enumerate(anchors):
            if i in screen['withheld'] or (group=='outside_prior' and r['prior_return'] is not None):
                continue
            room,a,b = r['scene'].split('--')
            item = (a if r['goal'][0]=='a' else b).removeprefix('akita_').replace('_',' ')
            where = 'on the plate' if r['goal'][1]=='p' else ('in the basket' if room in ('living','main') else 'in the wooden tray')
            row = screen['ledger'][str(i)]
            manifest['returns'].append(dict(instruction=f'put the {item} {where}',rgb=row['rgb'],motion=row['parent'],horizon=280))
        ref = result[group]['choices']
        keys = sorted(matching.panel.register(manifest)[1])
        rebuilt = matching.compare(manifest,ref['pin'],{k:packets[k] for k in keys},
                                   [left[k][0] for k in keys],[right[k][0] for k in reversed(keys)])
        need(pin(rebuilt)==pin(ref))
        print(group,ref['returns'],'hand-backs,',ref['unique_packets'],'packets per supervisor')
        for field in ('fixed_action','fixed_position','fallback'):
            print(field,ref[field])
        for name,menu in ref['menus'].items():
            print(name,'added / removed / changed skill',menu['added_retry'],menu['removed_retry'],menu['changed_controller'])
        print('both outright majorities',ref['both_majorities']['matrix'])
    print('Verified. Decision comparison SHA-256:',pin(result))
    return pin(result)


if __name__=='__main__':
    verify(Path(__file__).resolve().parent)
