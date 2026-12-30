"""Offline conjunction, not an on-policy episode. Requires complete and verified 284, 289 and 290 ledgers."""
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-290-rua-feedback-guard'))
import tools290 as tools
from tools290 import exam,e,api,frames,dump,pin,read,require
import vla_diag_rua_delegation_chain as chain


def audit():
    guard = tools.verify()
    route = e.evaluate()
    require(pin(route)==pin(read(e.HERE/'card.json')),'different initial decisions')
    result = dict(feedback=pin(guard),router=pin(route),new_calls=0,new_episodes=0)
    for phase in ('dev','transfer'):
        items = frames.panel(phase)[1]
        _,_,answers = exam.matched(phase)
        result[phase] = {}
        for m in exam.PEERS:
            folder = e.HERE if m=='8B' else e.prior.HERE
            log = read(folder/(phase+'.json.gz'))
            require(pin(log)==route[phase]['receipts' if m=='8B' else 'prior'],'different log')
            initial = {q['question']:q['letter'] for q in log['calls']}
            stats = chain.join(items,initial,answers[m])
            old = read(folder/'card.json')[phase]['card']
            for menu in api.MENUS:
                base = old['menus'][menu]['real']['layout']['split']
                for cond in api.CONDITIONS:
                    v = stats[cond][menu]
                    g = guard[phase][m]['card']['menus'][menu][cond]
                    require(v['selected']==base['exchanged'] and v['paired']==g['instruction']['both'] and
                            v['n']==base['pairs']==g['instruction']['total'] and
                            v['coverage']['pairs']==(1 if phase=='dev' else 42),'different conditioning')
            result[phase][m] = stats
    return result


if __name__=='__main__':
    require(len(sys.argv)==1,'offline verification only')
    report = audit()
    require(pin(report)==pin(read(HERE/'card.json')),'different conjunctions')
    print(dump(report).decode())
