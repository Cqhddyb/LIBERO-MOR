"""Second reader: literal menu lines, raw four-way scores and physical samples. No score imports."""
from collections import Counter
from hashlib import sha256

GOALS = ('ap-br','ar-bp')
ARMS = ('keep','reroute_b','regrasp_a','both')
METRICS = ('strict','witnessed','low_impact')
PAIRED = ('first_ok','second_ok','action_ok',*METRICS,'correct_witnessed')


def demand(condition, message):
    if not condition:
        raise ValueError(message)


def winner(call):
    values = call['logits']
    high = [k for k,v in enumerate(values) if v == max(values)]
    letter = 'INVALID' if len(high) != 1 else 'ABCD'[high[0]]
    demand(letter == call['letter'], 'letter disagrees with scores')
    return letter


def read_tools(plan, log):
    out = {}
    for query, call in zip(plan['requests'], log['calls'], strict=True):
        key = sha256(sha256(query['text'].encode()).digest()+bytes.fromhex(''.join(query['images']))).hexdigest()
        demand(key == query['key'] == call['question'], 'wrong response binding')
        lines = query['text'].splitlines()
        instruction = lines[-6].removeprefix('User: ').removesuffix('.')
        options = []
        for label, line in zip('ABCD', lines[-5:-1], strict=True):
            part, dest = line.removeprefix(label+': ').split('; send the second object to the ')
            demand(line.startswith(label+': ') and part in ('Flip the first delivery', 'Leave the first object alone')
                   and dest in ('wooden tray.', 'basket.'), 'unreadable tool line')
            options.append((part.startswith('Flip'), 'p' if dest == 'wooden tray.' else 'r'))
        rotation = 2*int(options[0][0])+int(options[0][1]=='r')
        demand([int(f)*2+int(r=='r') for f,r in options] == [(rotation+i)%4 for i in range(4)], 'wrong rotation')
        meta = instruction, tuple(query['images']), rotation
        label = winner(call)
        demand(meta not in out, 'duplicate semantic input')
        out[meta] = None if label == 'INVALID' else options['ABCD'.index(label)]
    return out


def outcome(goal, row):
    raw, ticket = row['physical'], row['ticket']
    fingers = raw['streams']['fingers']
    atoms = raw['streams']['atoms']
    clear = all(seq[270:280]=='0'*10 for seq in fingers.values())
    placements = [k for k in ('ap','ar') if clear and all(int(c)&1 for c in atoms[k][270:280])]
    status = 'unresolved' if len(placements)!=1 else ('ready' if placements[0]==goal[:2] else 'wrong')
    requested = set(goal.split('-'))
    end = all(int(x)&1 for a in requested for x in atoms[a][-10:])
    strict = end and all(s.endswith('0'*10) for s in fingers.values())
    direct = all(atoms[a].endswith('3'*10) for a in requested)
    opposite = any(int(x)&1 for a in set(atoms)-requested for x in atoms[a][-10:])
    required = [0,1,2] if ticket['arm'] in ('regrasp_a','both') else [0,2]
    moved = all(raw['events'][j][2] is not None for j in required)
    targets = ticket['scene'].split('--')[-2:]
    released = all(fingers[n+'_1'].endswith('0'*10) for n in targets)
    return status, dict(strict=strict, witnessed=strict and direct and moved and not opposite,
                        low_impact=end and released and raw['streams']['collateral']['minimal_effect'])


def evidence(items, tapes, selections, choices):
    arms = {}
    for r in tapes:
        t = r['ticket']
        for g in GOALS:
            key = t['slot'],g,t['branch']
            tab = arms.setdefault(key,{})
            demand(t['arm'] not in tab, 'duplicate physical branch')
            tab[t['arm']] = outcome(g,r)
    selected = set()
    records = {age: [{} for _ in range(4)] for age in ('fresh','reset')}
    query_keys = set()
    for i,(r,_,_) in enumerate(items):
        goal,slot = r['goal'],r['slot']
        for branch, capture, _ in items[i-i%2:i-i%2+2]:
            b = branch['goal']
            k = slot, goal, b
            if selections[slot,goal] == b:
                selected.add(k)
            tab = arms[k]
            state, keep = tab['keep']
            demand(set(tab) == set(ARMS) and all(st == state for st,_ in tab.values()), 'different state')
            for age, menus in records.items():
                rgb = capture['views'][1]['rgb'] if age=='fresh' else r['rgb'][1]
                for m, block in enumerate(menus):
                    key = r['instruction'],tuple(rgb),m
                    query_keys.add(key)
                    choice = choices[key]
                    retry = choice is not None and choice[0]
                    arm = None if choice is None else {
                        (False,True):'keep', (False,False):'reroute_b',
                        (True,True):'regrasp_a', (True,False):'both'}[retry,choice[1]==b[-1]]
                    action = choice is not None and state != 'unresolved' and retry == (state=='wrong')
                    dest = choice is not None and choice[1] == goal[-1]
                    tags = {state}
                    if arm is None:
                        tags.add('invalid')
                    if retry:
                        tags.add('retry')
                        if state=='ready':
                            tags.add('retry_on_ready')
                    if action:
                        tags.add('first_ok')
                    if dest:
                        tags.add('second_ok')
                    if action and dest:
                        tags.add('action_ok')
                    for metric in METRICS:
                        passes = {a for a, (_,v) in tab.items() if v[metric]}
                        if passes:
                            tags.add('available_'+metric)
                        if arm in passes:
                            tags.add(metric)
                            if 'keep' not in passes:
                                tags.add('gain_'+metric)
                        elif 'keep' in passes:
                            tags.add('loss_'+metric)
                            if retry:
                                tags.add('retry_loss_'+metric)
                            if arm is None:
                                tags.add('invalid_loss_'+metric)
                        if state=='wrong' and 'both' in passes and 'keep' not in passes:
                            tags.add('repair_only_'+metric)
                            if arm=='both':
                                tags.add('captured_'+metric)
                    if 'action_ok' in tags and 'witnessed' in tags:
                        tags.add('correct_witnessed')
                    demand(k not in block,'duplicate condition')
                    block[k] = (choice, tags)
    demand(query_keys == set(choices) and len(arms)==2*len(items), 'wrong request or branch inventory')
    return records,selected


def sets(blocks, metric):
    return set.intersection(*({k for k,(_,tags) in block.items() if metric in tags} for block in blocks))


def both(keys):
    return {(s,g) for s,g,b in keys if (s,g,GOALS[1-GOALS.index(b)]) in keys}


def grouped(keys):
    pairs = both(keys)
    return dict(placements=len(keys), paired=len(pairs),
                both_instructions=sum(g==GOALS[0] and (s,GOALS[1]) in pairs for s,g in pairs))


def independent(items, rows, plan, log, first, api, table):
    scores = {c['question']:winner(c) for c in first['calls']}
    selected = {}
    for r,_,_ in items:
        demand(r['order']==[1,-1], 'original layout changed')
        letter = scores[api.v.question(api.v.text(r['instruction'],'forward'),r['rgb'][1])]
        selected[r['slot'],r['goal']] = dict(A='ap-bp',B='ar-bp',C='ap-br',D='ar-br',INVALID='INVALID')[letter]
    records, picked = evidence(items, rows, selected, read_tools(plan,log))
    for age, blocks in records.items():
        v = table['views'][age]
        for block, menu in zip(blocks, v['menus'], strict=True):
            actual = menu['selected_forward']
            demand(menu['n']==len(block)==2*len(items) and actual['observed']==len(picked) and
                   actual['n']==len(items) and actual['no_dispatch']==list(selected.values()).count('INVALID') and
                   actual['shared_unmeasured']==sum(v in ('ap-bp','ar-br') for v in selected.values()), 'wrong coverage')
            for subset, target in ((block,menu['forced']),(picked,actual['counts'])):
                counts = Counter(v for k in subset for v in block[k][1])
                demand((not subset and target is None) or (subset and Counter(target)==counts), 'event mismatch')
            demand(menu['pairs']=={m:grouped(sets([block],m)) for m in PAIRED}, 'paired mismatch')
        demand(v['all_rotations']=={m:grouped(sets(blocks,m)) for m in PAIRED}, 'intersection mismatch')
    return records
