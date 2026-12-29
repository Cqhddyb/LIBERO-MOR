"""Independent time-window and dispatch check. Standard library; never reads an action tape."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/n) for n in ('codex-285-rua-physical-tools','codex-284-rua-paired-routers')]
import audit285 as a
from audit285 import read,require,pin,dump
import exam284 as e
import vla_diag_rua_handback_window as h

BANK = '9fc2f186899c5cbc18f19cfae4ebeb54d22ab0a241cc9b33cc4fac387eec9ee8'


def independent(refs,bank,log,report,old):
    scores = {q['question']:q['logits'] for q in log['calls']}
    for menu,names in [('forward',['TT','TB','BT','BB']),('reversed',['BB','BT','TB','TT'])]:
        checks = Counter()
        for r in refs:
            x,y = r['goal'].split('-')
            other = {'ap':'ar','ar':'ap'}[x]
            for i,rgb in enumerate(r['rgb']):
                v = scores[e.api.question(e.api.text(r['instruction'],menu),rgb)]
                if v.count(max(v))!=1:
                    checks.update(['no_dispatch'])
                    continue
                seq = bank[r['slot'],i,names[v.index(max(v))]]['streams']
                times = set(range(560))
                for stream in seq['fingers'].values():
                    times.difference_update(t for t,c in enumerate(stream) if int(c)>0)
                hits = {k:times.intersection(t for t,c in enumerate(s) if int(c)%2) for k,s in seq['atoms'].items()}
                end,mid = set(range(550,560)),set(range(270,280))
                if end<=hits[x]&hits[y]:
                    checks.update(['strict'])
                elif (mid<=hits[x])==(mid<=hits[other]):
                    checks.update(['uncertain_first'])
                elif mid<=hits[other]:
                    checks.update(['wrong_bin'])
                else:
                    checks.update(['second_missing' if end<=hits[x] else 'first_or_contact_late'])
        row = report[menu]['total']
        prior = old['menus'][menu]['real']['total']
        require(Counter(row['outcomes'])==checks and sum(checks.values())==prior['n']==row['n'] and
                checks['strict']==prior['strict'] and checks['no_dispatch']==prior['invalid'] and
                sum(row['alternatives'].values())==prior['switch_rescue'],'endpoints or windows changed')


def audit():
    refs,bank = a.evidence()
    prior = read(a.HERE/'card.json')
    second = read(e.HERE/'panel.json')
    require(pin(prior)=='12f4a5e5934c50fd81fa88ffafabb66223f5d6a41b93a754fe562bf459889eab' and
            pin(second)=='0819b8de3affbd11b252f54900713a63f67e47948aec9bc0cc83448f2a3751d1' and
            second['bank']==a.census(refs,bank)['bank']==BANK,'different ledger')
    pair = e.evaluate()
    require(pin(pair)==second['paired'],'log changed')
    card = dict(bank=BANK,handoff_tick=280,hz=20,window=10,new_episodes=0,new_choices=0)
    for phase,(_,part) in e.panels().items():
        sub = a.subset(bank,part)
        card[phase] = {}
        for tag,folder,old in [('2B',e.prior.HERE,prior[phase]),('8B',e.HERE,second[phase]['physical'])]:
            log = read(folder/(phase+'.json.gz'))
            answers = {c['question']:c['letter'] for c in log['calls']}
            result = h.grade(part,sub,answers)
            independent(part,sub,log,result,old)
            card[phase][tag] = result
    return card


def source():
    _,refs = a.swap.recount()
    _,entries = a.swap.base.inputs()
    jobs = a.branch_plan(entries,refs)
    require(all([j['goal'] for j in jobs[i:i+4]]==['ap-bp','ap-br','ar-bp','ar-br'] and
                len({j['reset'] for j in jobs[i:i+4]})==1 for i in range(0,600,4)),'different pairing')
    rows = a.old.load(a.HERE/'pilot.json.gz',a.PILOT)+a.old.load(a.HERE/'rest.json.gz',a.REST)
    require(len(rows)==600 and len({r['ticket']['key'] for r in rows})==600,'bad exchange ledger')
    require([r['ticket']['key'] for r in rows]==[j['key'] for j in jobs],'unpaired tickets')
    return [dict(index=i,key=r['ticket']['key'],receipt=r['replay'],commands=r['physical']['commands'])
            for i,r in enumerate(rows)]


def compare(digests):
    require(len(digests)==600,'missing prefixes')
    for row,old in zip(digests,source(),strict=True):
        require(a.valid(row['prefix']) and row==dict(old,prefix=row['prefix']),'incompatible trajectory')
    result = dict(tapes=len(digests),prefixes=pin(digests))
    for phase,start,stop in [('dev',0,16),('transfer',16,600)]:
        pairs = [(digests[i],digests[i+1]) for i in range(start,stop,2)]
        result[phase] = dict(pairs=len(pairs),same_commands=sum(x['prefix']==y['prefix'] for x,y in pairs))
    return result


if __name__=='__main__':
    require(len(sys.argv)==1,'verification only')
    doc = audit()
    doc['command_check'] = compare(read(HERE/'prefixes.json.gz'))
    require(pin(doc)==pin(read(HERE/'card.json')),'changed hand-back card')
    print('hand-back verified',pin(doc))
