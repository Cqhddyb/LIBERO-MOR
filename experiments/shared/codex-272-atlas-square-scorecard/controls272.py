"""Static controls, never policy or camera evidence. No simulator imports."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-270-atlas-destination-square')]
import vla_diag_destination_square_audit as audit
import independent270 as proof
import vla_diag_atlas_destination_square as compiler
from vla_diag_destination_square_audit import digest,encoded,need,read

MODES = ('split_only','two_starts','constant','incomplete')


def row(entry,mode):
    goal = entry['goal']
    a,b = goal[1],goal[4]
    if mode=='split_only' and a==b or mode=='two_starts' and entry['slot']>=2:
        a,b = ('r' if x=='p' else 'p' for x in (a,b))
    elif mode=='constant':
        a,b = 'p','r'
    elif mode=='incomplete':
        a = None
    atoms = {k:'0'*550+('3' if k[1]=={'a':a,'b':b}[k[0]] else '0')*10 for k in audit.ATOMS}
    return dict(request=entry['request'],reset=entry['reset'],protocol=digest(['synthetic',mode]),
                front=digest(['not-an-image','front',entry['slot']]),wrist=digest(['not-an-image','wrist',entry['slot']]),
                atoms=atoms,fingers={k:'0'*560 for k in audit.FINGERS})


def roster():
    jobs,rows,old,prior = proof.inputs(False)
    ledger = {(j['slot'],j['goal']):(j,r['replay']) for j,r in zip(jobs+old,rows+prior,strict=True)}
    entries = []
    admission = proof.recount(False)
    need(admission['square_slots']==list(range(4)),'pilot no longer matched')
    for i in admission['square_slots']:
        for goal in audit.GOALS:
            j,receipt = ledger[i,goal]
            meta,_ = compiler.SCENES[j['scene']].compile(0,goal)
            need(meta['bddl_sha256']==j['bddl'] and meta['semantic_id']==j['semantic'],'different task')
            entries.append(dict(slot=i,path=f'slot-{i:03}/{goal}',goal=goal,start=j['start'],reset=j['reset'],
                                request=j['request'],semantic=j['semantic'],bddl=j['bddl'],metadata=digest(meta),
                                witness=receipt))
    return dict(schema=audit.SCHEMA,card=digest(admission),camera_admitted=None,policy_calls=0,entries=entries)


def demo():
    d = roster()
    results = {mode:audit.score(d,digest(d),[row(e,mode) for e in d['entries']],digest(['synthetic',mode]))
               for mode in MODES}
    return dict(schema='synthetic-square-replies-v1',results=results,synthetic=True,real_policy_actions=0,
                real_camera_inputs=0,physical_trials=0)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    card = demo()
    path = HERE/'synthetic.json'
    if args.write:
        with path.open('xb') as stream:
            stream.write(encoded(card)+b'\n')
    need(digest(read(path))==digest(card),'different equal-SR card')
    print(digest(card))
    for mode,item in card['results'].items():
        print(mode,item['strict'],item['any_success'],item['all_four'],item['changes'])
