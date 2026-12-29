"""Offline recount of the paired visual tool opportunities, not physical successes."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/n) for n in ('codex-281-atlas-square-cameras','codex-264-atlas-tabletop-sorting')]
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import audit281 as base
from audit281 import dump,read,pin,require,valid
from independent264 import reasons
import vla_diag_rua_square_swap as keys

PLAN = '012cf1ad76ceaeabc7c16c505954467233d999b3d4fc2686d26a48c1fdb48c93'
ORIGINAL = '773bfd0cedc21a64f2cb66119d4a72ba0f37b733774562411b2a8836af049db7'
PILOT = 'b2d592df3145634ed590058e50a0f1e1a912d87ef017db6ba33041c44a0069de'
REST = '567c687c6846d57f1d7dffba79411e0daf2dcc6bf72611ef6fe21fbae622f570'


def side(pixels,moments):
    require(len(moments)==2 and all(type(v) is int and 0<=v<=255*n
            for v,n in zip(moments,pixels[:2],strict=True)),'impossible first moment')
    if not min(pixels[:2]):
        return 0
    offset = Fraction(moments[1],pixels[1])-Fraction(moments[0],pixels[0])
    return 0 if abs(offset)<16 else (1 if offset>0 else -1)


def identities(entries):
    jobs = []
    for t,j in entries:
        scene = keys.SCENES[j['scene']]
        meta,text = scene.compile(0,t['goal'])
        require(text!=keys.square.SCENES[j['scene']].compile(0,t['goal'])[1] and
                meta['semantic_id']==j['semantic'] and meta['seed']==j['seed'],'not an exchanged request')
        row = dict(seed=j['seed'],start_id=meta['start_id'],physical_sha256=meta['physical_sha256'],
                   request_id=meta['request_id'],bddl_sha256=meta['bddl_sha256'],metadata=pin(meta),reference=t['key'],
                   scene=scene.id,slot=t['slot'],room=j['room'],goal=j['goal'],semantic=j['semantic'])
        jobs.append(dict(row,key=pin([keys.VERSION,base.ROSTER,row])))
    require(pin(dict(profile=keys.VERSION,parent=base.ROSTER,minimum_gap=16,floor=86,pilot=[0,1,2,3],jobs=jobs))==PLAN,
            'wrong exchange roster')
    return jobs


def check_row(job,row,src,raw,source):
    a = raw['first']
    require(pin(raw)==src['receipt'] and src['key']==job['reference']==raw['ticket']['key'] and
            src['pixels']==a['pixels'] and src['mask']==a['mask'] and
            src['front']==a['views'][base.FRONT]['fields']['color'],'source misalignment')
    ticket = dict(plan=PLAN,slot=job['slot'],goal=job['goal'],key=job['key'],request=job['request_id'])
    require(set(row)=={'ticket','physical','capture'} and dump(row['ticket'])==dump(ticket),'wrong ticket')
    snap = row['physical']
    require(snap['initial']!=source['initial'] and snap['state']['end']!=source['state']['end'] and
            snap['frame']==source['frame'],'unchanged layout or different camera frame')
    invalid = reasons(snap)
    before = side(src['pixels'],src['x'])
    v = row['capture']
    if invalid:
        require(v is None,'not permitted to render')
        return sorted(invalid),None
    require(type(v) is dict and set(v)=={'after','samples','engine','first','second','x'},'unexpected field')
    fields = {k:v[k] for k in v if k!='x'}
    ctx = dict(reset=pin(snap),trace=snap['state']['trace'],end=snap['state']['end'])
    b = base.capture(dict(fields,ticket=ticket,**ctx),ticket,ctx)
    require(b['views'][base.FRONT]['fields']['color']!=src['front'],'identical front view')
    after = side(b['pixels'],v['x'])
    if min(src['pixels'][:4])<86:
        invalid.add('source_area')
    if min(b['pixels'][:4])<86:
        invalid.add('area')
    if not before*after:
        invalid.add('small_gap')
    elif after==before:
        invalid.add('unchanged_order')
    return sorted(invalid),[before,after]


def recount(pilot=False):
    summary,_ = base.verified()
    plan,entries = base.inputs()
    jobs = identities(entries)
    originals = read(HERE/'original.json.gz')
    physical = read(base.PARENT/'cpu.json.gz')['rows']
    old = base.read(base.HERE/'pilot.json.gz')+base.read(base.HERE/'rest.json.gz')
    lead = read(HERE/'pilot.json.gz')
    require(pin(lead)==PILOT and len(lead)==16 and pin(originals)==ORIGINAL and len(originals)==604 and
            pin(old)==summary['receipts'] and not summary['below_threshold'],'invalid source')
    rows = lead
    if not pilot:
        tail = read(HERE/'rest.json.gz')
        require(pin(tail)==REST and len(tail)==588,'wrong remainder')
        rows = lead+tail
    good,bad,orders,refs = [],{},[],[]
    rooms = {k:dict(starts=0,physical=0,captured=0,paired=0) for k in base.ROOMS}
    colors = set()
    for i in range(0,len(rows),4):
        slot,room = jobs[i]['slot'],jobs[i]['room']
        block = rows[i:i+4]
        require(len({pin([r['physical'],r['capture']]) for r in block})==1,'instruction drift')
        checked = [check_row(jobs[k],rows[k],originals[k],old[k],physical[slot]['branches'][0])
                   for k in range(i,i+4)]
        require(checked==[checked[0]]*4,'inconsistent positions')
        why,order = checked[0]
        count = rooms[room]
        count['starts'] += 1
        count['physical'] += int(not reasons(rows[i]['physical']))
        if rows[i]['capture'] is not None:
            count['captured'] += 1
            front = rows[i]['capture']['first']['views'][base.FRONT]['fields']['color']
            require(front not in colors,'duplicate exchanged image')
            colors.add(front)
        if why:
            bad[str(slot)] = why
            continue
        count['paired'] += 1
        good.append(slot)
        orders.append(order)
        for k in range(i,i+4):
            j = jobs[k]
            views = [r['first']['views'] for r in (old[k],rows[k]['capture'])]
            instruction = keys.square.SCENES[j['scene']].detail(j['goal'])['instruction']
            refs.append(dict(slot=slot,room=room,scene=j['scene'],instruction=instruction,goal=j['goal'],
                             semantic=j['semantic'],order=order,keys=[j['reference'],j['key']],
                             rgb=[[v[c]['fields']['color'] for c in (base.FRONT,base.WRIST)] for v in views]))
    require(good and all(order==[1,-1] for order in orders),'different source side')
    blind = [{g:[keys.route(g,1)]*2 for g in keys.square.GOALS} for pair in orders]
    oracle = [{g:[keys.route(g,s) for s in pair] for g in keys.square.GOALS} for pair in orders]
    word = keys.score(orders,blind)
    ideal = keys.score(orders,oracle)
    n = len(good)
    require(word['by_goal']['split']['both']==0 and word['by_goal']['shared']['both']==2*n and
            word['selected_correct']==6*n and ideal['selected_correct']==8*n and ideal['all_eight']==n,
            'unexpected deterministic controls')
    result = dict(plan=PLAN,original=ORIGINAL,receipts=pin(rows),pilot=pilot,starts=len(rows)//4,
                  new_requests=len(rows),new_captures=4*len(colors),by_surface=rooms,admitted=good,excluded=bad,
                  exclusions=dict(Counter(n for v in bad.values() for n in v)),paired_intents=len(refs),
                  paired_meanings=len({r['semantic'] for r in refs}),roster=pin(refs),word_order=word,
                  spatial_key=ideal,real_model_calls=0,execution_score=None)
    return result,refs


if __name__=='__main__':
    require(sys.argv[1:] in ([],['pilot']),'unexpected arguments')
    report,refs = recount(len(sys.argv)==2)
    if len(sys.argv)==1:
        require(dump(report)==dump(read(HERE/'card.json')),'changed report')
    print(dump(report).decode())
