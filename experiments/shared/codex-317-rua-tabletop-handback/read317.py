"""Read-only intersection of 267 controls and 307 requests; no participant ledgers."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ATLAS = HERE.parent/'codex-310-atlas-tabletop-policies'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(ATLAS)]
import vla_diag_rua_tabletop_handback as api
from vla_diag_rua_tabletop_handback import need
import vla_diag_rua_handback_window as old
import vla_diag_atlas_sorting_kit as kit
import receipt310 as schedule
from receipt310 import pin,read

RELEASE = '6a870fb241d33f09bed2bb5c92a2678842eb83dd5b9300bde2b3b5ac47178327'
INDEX = 'a4ac9182ecde5a5638e508e0784d597acbef5f6ea5201c8a478cf27adb37708a'


def confirm(streams,windows):
    """Independent per-tick streaks; verify the original ten-tick hand-back rule as well."""
    streak = [0,0]
    touches,last,indirect = 0,[0,0],[0,0]
    for t in range(1,281):
        if any(int(seq[t-1]) for seq in streams['fingers'].values()):
            touches = t
        for i,atom in enumerate(('ap','ar')):
            mask = int(streams['atoms'][atom][t-1])
            if mask & 1:
                last[i] = t
            if mask!=3:
                indirect[i] = t
            streak[i] = streak[i]+1 if mask&1 and touches!=t else 0
        if t in api.TIMES:
            which = int(streak[0]>=10)+2*int(streak[1]>=10)
            mark = ('unconfirmed','tray','basket','ambiguous')[which]
            other = support = None
            if which in (1,2):
                support = indirect[which-1]<=t-10
                other = last[2-which]<=t-10
            need(windows[str(t)]==dict(location=mark,free=touches<=t-10,supported=support,no_opposite=other),
                 'streak reader disagreement')
    for g in api.GOALS:
        need(old.first(g,streams)['at_return']==api.relative(windows['280']['location'],g),'288 disagreement')


def build():
    release = read(kit.KIT/'release.json')
    need(pin(release)==RELEASE,'unknown release')
    summary,files,roster = kit.build(release['summary']['inputs']['cameras'],'full')
    need(pin(summary)==pin(release['summary']) and kit.sha(files['index.json'])==INDEX,'changed roster')
    ledger = json.loads(files['screening.json'])
    plan = schedule.locked()
    need(plan['kit']==RELEASE and plan['index']==INDEX and list(roster)==[r['request'] for r in plan['rows']],
         'not the same tabletop requests')
    jobs = read(kit.WITNESS/'plan.json.gz')
    rows = read(kit.WITNESS/'pilot.json')+read(kit.WITNESS/'rest.json.gz')
    need(pin(jobs)==kit.motion.ROSTER and pin(rows)==summary['inputs']['replays'] and len(rows)==350,'motion drift')
    admitted,excluded = [],[]
    for i,(j,row) in enumerate(zip(jobs['jobs'],rows,strict=True)):
        flags = kit.motion.count(i,j,row)
        slot,request = j['slot'],j['request']
        screen = ledger[slot]
        need(j['start']==screen['start'] and j['scene'].split('--')[1]==screen['surface'] and
             j['goal']==api.GOALS[i%2] and flags['witnessed']==screen['motion'][i%2], 'misbound demonstration')
        initial = api.inspect(j['goal'],row['physical']['streams'])
        confirm(row['physical']['streams'],initial['windows'])
        ref = dict(slot=slot,surface=screen['surface'],request=request,start=j['start'],source=i,
                   replay=row['replay'],witness_final=flags['witnessed'],**initial)
        if request in roster:
            task = roster[request]
            need(screen['status']=='admitted' and task['slot']==slot and task['evidence']['replay']==row['replay']
                 and task['evidence']['witness']==j['key'] and task['task']['goal']==j['goal'] and
                 task['task']['semantic_id']==j['semantic'] and flags['witnessed'],'changed task proof')
            admitted.append(ref)
        else:
            need(screen['status']=='motion_only_failed','unexpected missing direction')
            excluded.append(ref)
    need(len(excluded)==22 and list(roster)==[x['request'] for x in admitted] and len(admitted)==328 and
         [r['slot'] for r in admitted[:8:2]]==[0,1,2,3] and len({r['request'] for r in admitted+excluded})==350,
         'partial or reordered panel')
    surfaces = {k:api.summarize([x for x in admitted if x['surface']==k]) for k in kit.motion.TABLES}
    full = api.summarize(admitted)
    parts = dict(pilot=api.summarize(admitted[:8]),remaining=api.summarize(admitted[8:]))
    for t,v in full['windows'].items():
        for table in (surfaces,parts):
            for k in ('known','finger_contact','opposed_resets','aligned_resets','supported_without_opposite'):
                need(sum(g['windows'][t][k] for g in table.values())==v[k],'inconsistent split')
    index = dict(admitted=admitted,motion_excluded=excluded)
    return dict(schema='rua-tabletop-first-return-v1',plan=schedule.PLAN,release=RELEASE,inputs=summary['inputs'],
                reset_exclusions=sum(x['status']=='reset_excluded' for x in ledger),full=full,parts=parts,
                surfaces=surfaces,motion_excluded=api.summarize(excluded),index=pin(index),
                handback_views=None,equal_budget_branches=None,eligible_switch_pairs=None,score=None,
                new_model_calls=0,new_trajectories=0),index


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    card,index = build()
    p,q = HERE/'readiness.json',HERE/'branches.json.gz'
    if sys.argv[1]=='write':
        need(not p.exists() and not q.exists(),'existing evidence')
        with q.open('xb') as out:
            out.write(gzip.compress(kit.encode(index)+b'\n',mtime=0))
        with p.open('x',encoding='utf8',newline='\n') as out:
            out.write(json.dumps(card,indent=2,sort_keys=True,allow_nan=False)+'\n')
    need(pin(read(p))==pin(card) and pin(read(q))==card['index'],'changed evidence')
    print(pin(card),card['index'])
    print(json.dumps(card['full'],sort_keys=True))
