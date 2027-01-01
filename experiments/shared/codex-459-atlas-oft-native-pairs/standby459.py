"""Read-only capacity monitor for two pinned roles. A window is never a lease."""
import math


ROLES = ('policy', 'physics')


def candidates(view, node, role, eligible):
    """The caller additionally checks local exclusions, identity and per-role machine health."""
    policy = view['policy']
    rows = [r for r in view['recommended_nodes'] if r['alias']==node]
    if len(rows)!=1 or node not in policy['preferred_hosts'] or node in policy['blocked_hosts']:
        return set()
    x = rows[0]
    if (role not in ROLES or x['status']!='online' or x['tier']!='preferred' or x['allowed'] is not True
            or x['has_distributed_job'] is not False or x['health']['level']!='healthy' or not x['health']['ok']
            or not eligible(x,policy,role) or min(x['exclusive_allocatable_count'],x['effective_allocatable_count'])<=0
            or (x['max_gpus_cap'] is not None and not x['remaining_quota']>0)):
        return set()
    free = set(x['usable_free_gpus']).intersection(x['allowed_gpus'])
    free.difference_update(x['blocked_gpus'],policy['blocked_gpus'].get(node,[]),x['my_occupied_gpus'])
    free.difference_update(r['gpu'] for group in ('leased_gpus','cooling_down_gpus') for r in x[group])
    if role=='physics':
        free.difference_update(x['no_egl_gpus'])
    if any(type(g) is not int or g<0 or g>=x['total_gpus'] for g in free):
        return set()
    return free


class Window:
    """Advance only on fresh, independent samples, never across policy changes or missing hosts."""
    def __init__(self, nodes, resolve, eligible):
        if set(nodes)!=set(ROLES) or len(set(nodes.values()))!=2:
            raise ValueError('need two distinct roles')
        self.nodes = dict(nodes)
        self.resolve = resolve
        self.addresses = self.identities()
        self.eligible = eligible
        self.reset()

    def identities(self):
        pair = tuple(self.resolve(self.nodes[k]) for k in ROLES)
        if not all(pair) or pair[0]==pair[1]:
            raise ValueError('aliased endpoints')
        return pair

    def reset(self):
        self.since = {k:{} for k in ROLES}
        self.last = self.revision = None

    def observe(self, view, now):
        try:
            ts = view['generated_at']
            version = view['policy']['updated_at']
            if (view['ok'] is not True or view['monitor_online'] is not True or view['policy']['version']!=2
                    or view['policy']['mode']!='strict_preferred_only' or not version or not math.isfinite(ts)
                    or not -2<=now-ts<10 or self.addresses!=self.identities()):
                raise ValueError('stale, changed or untrusted status')
            if self.last is None or not 0<ts-self.last<18 or self.revision!=version:
                self.reset()
            live = {k:candidates(view,self.nodes[k],k,self.eligible) for k in ROLES}
            if not all(live.values()):
                self.reset()
                return None
            for k in ROLES:
                self.since[k] = {g:self.since[k].get(g,ts) for g in live[k]}
            self.last,self.revision = ts,version
            ready = {k:sorted(g for g,t in self.since[k].items() if ts-t>=120) for k in ROLES}
            return ready if all(ready.values()) else None
        except Exception:
            self.reset()
            raise
