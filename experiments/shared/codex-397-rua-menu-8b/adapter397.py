"""Run in a fresh interpreter against the pinned external host only, never the repo SDK.

Binary pipe to the site transport: two RGB frames and canonical prompt in,
canonical JSON line out. The transport enforces isolation and hard deadlines.
"""
import json
from pathlib import Path
import sys


def main(root,plan,images,directory):
    sys.path.insert(0,str(root))
    import menu
    from menu import need,enc,sha,pin,wire
    for name in ('menu','order','wire379','vla_diag_rua_menu_pairs','vla_diag_rua_order_selector',
                 'vla_diag_atlas','vla_diag_atlas_slide','vla_diag_atlas_ordered_alignment'):
        need(Path(sys.modules[name].__file__).resolve()==root/(name+'.py'),'non-kit dependency')
    spec = menu.order.read(plan)
    actor,anchor = (spec['registration'][k] for k in ('actor','panel'))
    cat,panel,_ = menu.load(anchor)
    registration,cases = menu.registration(panel,actor)
    need(pin(registration)==spec['commitment'] and pin(cases)==spec['inputs'] and
         pin(spec['declaration'])==actor,'registration mismatch')
    used,seen = [],set()
    def load(i):
        need(i not in seen,'duplicated image load')
        seen.add(i)
        return tuple((images/str(i)/(v+'.rgb')).read_bytes() for v in menu.VIEWS)
    def exchange(packet,limit):
        need(limit==120 and sha(packet)==cases[len(used)]['packet'],'unexpected issue')
        used.append(sha(packet))
        need(sys.stdout.buffer.write(packet)==len(packet),'incomplete packet')
        sys.stdout.buffer.flush()
        response = sys.stdin.buffer.readline(256)
        need(response.endswith(b'\n') and response==enc(json.loads(response))+b'\n','noncanonical response')
        return response
    seal = menu.run(anchor,actor,spec['commitment'],directory,load,exchange)
    need(len(set(used))==len(used)==128 and len(seen)==32,'incomplete run')
    print('sealed',seal,file=sys.stderr,flush=True)


if __name__=='__main__':
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise ValueError('requires -B -I -S')
    main(*(Path(p).resolve() for p in sys.argv[1:]))
