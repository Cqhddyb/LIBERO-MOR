"""Independent last-ten and four-path reconstruction from the old physical stream archives."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import recount347 as alt
from recount347 import GOALS,need,pin,HERE


def window(d,goal):
    a,b = goal.split('-')
    streams = d['streams']
    def count(seq):
        return seq.count('1',830)+seq.count('3',830)
    free = list(zip(*streams['fingers'].values(),strict=True))[830:].count(('0',)*5)
    x,y = map(count,[streams['atoms'][a],streams['atoms'][b]])
    return dict(A=x,B=y,free=free,strict=x+y+free==30)


def check():
    doc = json.loads((HERE/'branches.json').read_bytes())
    need(alt.recount()==doc['parent'])
    tables = alt.physical()
    labels = ['ready_wait','ready_retry','wrong_wait','wrong_retry']
    need(doc['order']==labels and len(doc['pairs'])==8)
    found = set()
    for case in doc['pairs']:
        s,g = case['slot'],case['goal']
        need((s,g) not in found)
        found.add((s,g))
        for mode,bank in tables.items():
            bits = [None]*4
            for start in GOALS:
                for retry in (0,1):
                    arm = alt.route(retry,start!=g)
                    values = alt.events(bank[s,start,arm],g,arm)
                    j = 2*int(not values['ready'])+retry
                    need(bits[j] is None)
                    bits[j] = '1' if values['strict'] else '0'
            code = ''.join(bits)
            need(code==case['options'][mode])
            if mode!='f32':
                def successes(text):
                    return {labels[i] for i,v in enumerate(text) if v=='1'}
                prev,now = map(successes,(case['options']['f32'],code))
                delta = case['changes'][mode]
                valid = {labels[0],labels[3]}
                need(delta['entered']==(prev!=valid==now) and delta['exited']==(now!=valid==prev) and
                     prev-now==set(delta['paths_lost']) and now-prev==set(delta['paths_gained']))
    need(found=={(i,g) for i in range(4) for g in GOALS})
    main = json.loads((HERE/'card.json').read_bytes())['participants']
    for k,subject in main.items():
        for row,item in zip(subject['rows'],doc['choices'][k],strict=True):
            need(all(row[name]==item[name] for name in ('index','position','arm')))
            s,g,i = row['position']
            if not row['arm']:
                need(item['windows'] is item['commands_correct'] is item['flips'] is None)
                continue
            w = {m:window(bank[s,i,row['arm']],g) for m,bank in tables.items()}
            need(w==item['windows'] and item['commands_correct']==row['outcomes']['f32']['correct'] and
                 item['flips']=={m:w[m]['strict']-w['f32']['strict'] for m in ('q127','q7')})
    return pin(doc)


if __name__=='__main__':
    print(check(),'all eight opportunity rows and both complete rosters agree')
