"""Independent bit mask recount of the matched 284 and 290 decisions, from logits, not final percentages."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit291 import HERE,tools,exam,e,frames,api,read,pin,dump,require,audit
from recount290 import labels


def choices(log,names):
    result = {}
    for c in log['calls']:
        scores = c['logits']
        top = [i for i,x in enumerate(scores) if x==max(scores)]
        require(c['question'] not in result,'repeated question')
        result[c['question']] = names[top[0]] if len(top)==1 else 'invalid'
    return result


def check(items,first,second,summary):
    for cond,tick in [('fresh',1),('before_release',0),('reset',None)]:
        masks = []
        for reverse,menu in [(False,'forward'),(True,'reversed')]:
            # The first named object is on the right in the exchanged view.
            branches = ['ap-bp','ar-bp','ap-br','ar-br']
            responses = ['continue','misplaced','neither','review']
            start = choices(first,branches[::-1] if reverse else branches)
            guard = choices(second,responses[::-1] if reverse else responses)
            selected = physical = paired = 0
            exact = {k:0 for k in summary[cond][menu]['selected_branch']}
            for i,(ref,_,_) in enumerate(items):
                g = ref['goal']
                dispatch = start[api.v.question(api.v.text(ref['instruction'],menu),ref['rgb'][1])]
                if dispatch in ('ap-bp','ar-br'):
                    exact['unobserved_shared'] += 1
                elif dispatch=='invalid':
                    exact['no_dispatch'] += 1
                else:
                    exact['split'] += 1
                selected |= int(dispatch==g)<<i
                verified = set()
                for r,record,trace in items[i//2*2:i//2*2+2]:
                    key = r['goal']
                    state,end = labels(trace,g)
                    if key==g:
                        physical |= int(end)<<i
                    views = r['rgb'][1] if tick is None else record['views'][tick]['rgb']
                    decision = guard[api.v.question(api.prompt(ref['instruction'],menu),views)]
                    if (state,decision) in (('ready','continue'),('wrong_bin','misplaced')):
                        verified.add(state)
                    if dispatch==key:
                        if dispatch==g and end:
                            exact['selected_strict'] += 1
                            if decision not in ('continue','invalid'):
                                exact['strict_interrupt'] += 1
                            else:
                                exact['strict_'+decision] += 1
                        if dispatch!=g:
                            exact['other_split'] += 1
                            if state=='wrong_bin':
                                exact['other_split_wrong_bin'] += 1
                                if decision=='misplaced':
                                    exact['other_split_reported'] += 1
                                if decision in ('continue','invalid'):
                                    exact['other_split_'+decision] += 1
                paired |= int(len(verified)==2)<<i
            active = selected & physical & paired
            out = summary[cond][menu]
            require(all(v.bit_count()==out[k] for k,v in [('selected',selected),('feasible',physical),
                   ('paired',paired),('selected_and_feasible',selected&physical),('joint',active)]) and
                   exact==out['selected_branch'],'different conjunction or observed branches')
            masks.append(active)
        masks.append(masks[0]&masks[1])
        for name,mask in zip(('forward','reversed','both_menus'),masks,strict=True):
            out = summary[cond][name]
            require(mask.bit_count()==out['joint'] and out['both_goals']==sum((mask>>i)&3==3 for i in
                    range(0,len(items),2)),'different starts')
            for room,row in out['coverage']['leave_one_surface_out'].items():
                keep = sum(1<<i for i,(r,_,_) in enumerate(items) if r['room']!=room)
                require(row==dict(n=keep.bit_count(),joint=(keep&mask).bit_count()),'surface dependence changed')


def verify():
    card = audit()
    require(pin(card)==pin(read(HERE/'card.json')),'different result')
    for phase in ('dev','transfer'):
        items = frames.panel(phase)[1]
        for m in exam.PEERS:
            original = read((e.HERE if m=='8B' else e.prior.HERE)/(phase+'.json.gz'))
            feedback = read(exam.HERE/(phase+'-'+m+'.json.gz'))
            check(items,original,feedback,card[phase][m])
    return card


if __name__=='__main__':
    require(sys.argv[1:] in ([],['--json']),'use --json or no arguments')
    result = verify()
    if len(sys.argv)>1:
        print(dump(result).decode())
    else:
        print('Transfer: choose / pass both feedback checks / choose AND execute AND supervise')
        for model,summary in result['transfer'].items():
            for name in ('forward','reversed'):
                r = summary['fresh'][name]
                print(model,name,r['selected'],r['paired'],r['joint'],'of',r['n'])
        print('Same intent and fixed physical recordings. Not an online episode score.')
