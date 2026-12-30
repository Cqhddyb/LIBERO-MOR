"""Reconstruct feedback and dispatch from all four scores; check opportunity sets by exact request."""


def check(items,menu,age,api,initial,guard,rows,output):
    def decode(log,labels):
        if menu=='reversed':
            labels = labels[::-1]
        result = {}
        for call in log['calls']:
            scores = call['logits']
            winners = [k for k,x in enumerate(scores) if x==max(scores)]
            result[call['question']] = labels[winners[0]] if len(winners)==1 else 'invalid'
        return result
    start = decode(initial,['ap-bp','ar-bp','ap-br','ar-br'])
    answer = decode(guard,['continue','misplaced','neither','review'])
    by = {(w['ticket']['slot'],w['ticket']['branch'],w['ticket']['arm']):w['physical'] for w in rows}
    issued,alert,go,wrong = set(),set(),set(),set()
    passes = {k:{'strict':set(),'witnessed':set()} for k in ('keep','both')}
    for i,(ref,_,_) in enumerate(items):
        slot,user = ref['slot'],ref['goal']
        dispatch = start[api.v.question(api.v.text(ref['instruction'],menu),ref['rgb'][1])]
        for branch,record,_ in items[2*(i//2):2*(i//2)+2]:
            route = branch['goal']
            key = slot,user,route
            if dispatch==route:
                issued.add(key)
            rgb = branch['rgb'][1] if age=='reset' else record['views'][int(age=='fresh')]['rgb']
            choice = answer[api.v.question(api.prompt(ref['instruction'],menu),rgb)]
            if choice=='misplaced':
                alert.add(key)
            elif choice=='continue':
                go.add(key)
            for option in passes:
                raw = by[slot,route,option]
                atoms = raw['streams']['atoms']
                fingers = raw['streams']['fingers']
                if option=='keep' and all(not int(d) for s in fingers.values() for d in s[270:280]):
                    hits = [k for k in ('ap','ar') if all(int(v)&1 for v in atoms[k][270:280])]
                    if len(hits)==1 and hits[0]!=user[:2]:
                        wrong.add(key)
                if any(int(v) for s in fingers.values() for v in s[-10:]):
                    continue
                want = set(user.split('-'))
                if not all(int(v)&1 for k in want for v in atoms[k][-10:]):
                    continue
                passes[option]['strict'].add(key)
                if (all(raw['events'][j][-1] is not None for j in ([0,1,2] if option=='both' else [0,2])) and
                    all(v=='3' for k in want for v in atoms[k][-10:]) and
                    not any(int(v)&1 for k in set(atoms)-want for v in atoms[k][-10:])):
                    passes[option]['witnessed'].add(key)
    all_keys = {(ref['slot'],ref['goal'],g) for ref,_,_ in items for g in api.GOALS}
    for label,scope in (('forced',all_keys),('selected',issued)):
        stats = output[label]
        if stats['observed']!=len(scope):
            raise ValueError('different selected starts')
        for metric in ('strict','witnessed'):
            d = stats[metric]
            k = passes['keep'][metric]&scope
            b = passes['both'][metric]&scope
            host = (k & go)|(b & alert)
            for field,ids in [('always_keep',k),('report_stop',k&go),('host_credit',host),('paired_gain',host-k),
                              ('paired_loss',k-host),('wrong_repair_only',(b-k)&wrong),
                              ('wrong_repair_only_reported',(b-k)&wrong&alert)]:
                if len(ids)!=d[field]:
                    raise ValueError('different '+field)
            if label=='forced':
                pairs = sum((s,g,'ap-br') in host and (s,g,'ar-bp') in host for s,g in {i[:2] for i in scope})
                if pairs!=stats['both_prefixes'][metric]:
                    raise ValueError('different paired coverage')
            for origin,group in stats['wrong'].items():
                part = {z for z in wrong&scope if origin=='all' or origin==('basket' if z[1]=='ap-br' else 'tray')}
                if (group['n'],group['reported'],group[metric]['reported_pass'],group[metric]['reported_only_repair'])!=(
                        len(part),len(part&alert),len(part&alert&b),len(part&alert&(b-k))):
                    raise ValueError('different report opportunity overlap')
