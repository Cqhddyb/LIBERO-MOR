"""Second path: use the original source layouts directly, before conversion to common bits."""

def recount(split, shared, objects):
    if set(split)!={'ap-br','ar-bp'}:
        raise ValueError('missing split')
    result = {}
    for i,obj in enumerate('ab'):
        data = split[('ap-br','ar-bp')[i]]['dual']['atoms']
        stream = shared['streams']
        body = objects[i]+'_1'
        def local(k, packed):
            who = objects['ab'.index(k)]+'_1'
            which = []
            for suffix,label in zip('pr',('plate','receiver')):
                atom = k+suffix
                for t in range(550,560):
                    if packed:
                        good = stream['atoms'][atom][t]=='3' and stream['fingers'][who][t]=='0'
                    else:
                        good = int(data[atom][t])%4==3 and int(data[atom][t])<4
                    if not good:
                        break
                else:
                    which.append(label)
            if len(which)==2:
                return 'both'
            return which[0] if which else 'neither'
        left,right = local(obj,False),local(obj,True)
        if {left,right} & {'both','neither'}:
            label = 'unresolved'
        elif left==right:
            label = 'same_'+left
        else:
            label = 'follows' if left=='plate' else 'reverse'
        hit = any(int(v)>=4 for v in data[obj+'r'])
        after = any(v!='0' for v in stream['fingers'][body])
        unchanged = 'ba'[i]
        a,b = [local(unchanged,flag)=='receiver' for flag in (False,True)]
        result[obj] = dict(split=left,shared=right,change=label,
            contact=('both' if after else 'split_only') if hit else ('shared_only' if after else 'neither'),
            unchanged=('retained' if b else 'lost') if a else ('gained' if b else 'neither'))
    return result


def verify_counts(summary,records):
    changes = [v for pair in records.values() for v in pair.values()]
    def check(ok):
        if not ok:
            raise ValueError('counts do not reproduce input events')
    check(summary['starts']==len(records) and summary['edits']==len(changes)==2*len(records))
    for field,source in [('changed','change'),('fixed','unchanged')]:
        check(sum(summary[field].values())==len(changes))
        for k,n in summary[field].items():
            check(sum(v[source]==k for v in changes)==n)
    for before,cells in summary['destinations'].items():
        for after,n in cells.items():
            check(n==sum((v['split'],v['shared'])==(before,after) for v in changes))
    uncertain = [v for v in changes if v['change']=='unresolved']
    hits = summary['unresolved_contact']
    check((hits is None)==(not uncertain))
    if uncertain:
        check(sum(hits.values())==len(uncertain))
        for label,n in hits.items():
            check(n==sum(v['contact']==label for v in uncertain))
    both = sum(all(r['change']=='follows' for r in pair.values()) for pair in records.values())
    none = sum(not any(r['change']=='follows' for r in pair.values()) for pair in records.values())
    check(summary['follows_per_start']==[none,len(records)-both-none,both])
