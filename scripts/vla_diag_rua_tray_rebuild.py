"""Reconstruct the tray decision packets from checked assets and sensor tools, without a VLM.

Each job ends when the hand is returned at tick 240. Never perform a final
maneuver or issue a model request. This is a trusted evaluator, not a policy.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
sys.path.insert(0,str(SHARED/'codex-176-rua-tray-hybrid'))
import physics176 as scene
from physics176 import PLAN, encode, live, need, optics, pc, sha, sim, skill, wire
import infer176 as interface
import routes175 as routes

SCHEMA = 'tray-rgb-regeneration-183-v1'
HOLD = '52e7ce2a1625bae931709b9fd932c1ab370c094ae9dfba20f35e8c49192edc0a'
ONLINE = '484047cf38f977ec9d2142ec43a8d6538c6e44daad15eba8d182fc265fdadedd'
PAIR = (0,3)


@lru_cache(None)
def reference():
    plan = skill.read(SHARED/'codex-180-rua-tray-opposite-intents/freeze.json',HOLD)
    raw = gzip.decompress((scene.HERE/'episodes.json.gz').read_bytes())
    need(sha(raw)==plan['source']==ONLINE,'unrecognized trial source')
    records = json.loads(raw)['records']
    result = []
    for slot,s in enumerate(plan['states']):
        i = s['index']
        c,r = PLAN[i],records[i]
        row = r['row']
        target = (wire.OPTIONS[0][c.item],wire.OPTIONS[1]['pr'.index(c.goal[1])])
        proof = s['branches']['direct']['proof']
        need(s['slot']==slot and c.fault and s['request']==c.key==row['key'] and s['room']==c.room and
             s['layout']==c.init and s['goal']==c.goal==row['goal'] and tuple(live.words(row)[:2])==target and
             proof['target_mask']==row['physical']['target_mask']==3 and
             proof['prefix']==row['physical']['prefixes']['240']==s['branches']['delegate']['proof']['prefix'] and
             s['rgb']==r['queries'][2]['rgb'] and proof['opening']==row['online']['decisions'][2]['opening'],
             'unmatched opportunity')
        result.append((s,c,r,target))
    need(len({s['index'] for s,_,_,_ in result})==len(result)==36 and
         [j for j,(s,_,_,_) in enumerate(result) if (s['room'],s['layout'],s['landing'])==('kitchen',0,'plate')]
         ==list(PAIR),'unexpected roster')
    return result


def packet_proof(slot,stage,packet):
    s,c,r,route = reference()[slot]
    d = r['queries'][stage]
    opening = r['row']['online']['decisions'][stage]['opening']
    k,_,rgb = wire.unpack(packet)
    needed = c.meta(list(route[:stage]),opening)
    legacy,visible = sha(packet),sha(interface.packet(packet))
    need(k==stage and json.loads(packet)['meta']==needed and d['rgb']==live.rgb_pins(rgb) and
         legacy==d['legacy'] and d['reply']['query']==visible,'sensor, history or gripper drift')
    return [legacy,visible]


def validate(slot,receipt):
    s,c,r,_ = reference()[slot]
    grants = [dict(start=a,end=b,limit=b,reason='completed',remaining=280-b,returned=True,can_act=True)
              for a,b in ((0,140),(140,240))]
    need(grants==r['control']['grants'][:2],'unexpected return budget')
    checks = dict(prefix=r['row']['physical']['prefixes']['240'],target_mask=3,
                  grants=grants,requests=6,captures=6)
    expected = dict(slot=slot,index=s['index'],request=c.key,checks=checks,
                    packets=[[q['legacy'],q['reply']['query']] for q in r['queries'][:3]])
    need(encode(receipt)==encode(expected),'incomplete prefix, camera or hand-back receipt')


def summary(rows,pilot):
    slots = PAIR if pilot else range(36)
    for slot,row in zip(slots,rows,strict=True):
        validate(slot,row)
    n = len(rows)
    return dict(schema=SCHEMA,plan=HOLD,source=ONLINE,phase='pilot' if pilot else 'complete',
                physical_prefixes=n,prefix_ticks=240*n,hand_backs=2*n,packet_pairs=3*n,
                prefix_camera_reads=6*n,starts=2 if pilot else 10,tool_calls=4 if pilot else 20,
                new_policy_calls=0,new_episodes=0,rows=rows)


def tools(root,split):
    base = root/split
    base.mkdir()
    need(skill.configure(base)==skill.prior()['stack'],'simulator stack drift')
    skill.sensor.software_device()
    skill.jaw.verify_robot()
    views = base/'sensors'
    views.mkdir()
    for room in skill.ROOMS:
        (views/room).mkdir()
        for i in skill.SPLITS[split]:
            t = skill.trial(room,i,'ap')
            frames = skill.capture(views/room/str(i),t,scene.PROOF[room],store=True)
            need(encode(frames)==encode(scene.PROOF[room]['captures'][i]['views']),'calibration drift')
    optics.run(base/'primary',views,split)
    primary = skill.read(base/'primary/detections.json')
    routes.additional(base/'extra',views,base/'primary',split,primary)
    validate_tools(root,split)


def validate_tools(root,split):
    base = root/split
    primary = skill.read(base/'primary/detections.json')
    extra = skill.read(base/'extra/additional.json')
    decisions = routes.decisions(split,primary,extra)
    expected = scene.motion.development() if split=='dev' else scene.motion.transfer()
    need(encode(decisions)==encode(expected) and all(extra['rows']),'fresh tool output differs')
    # Validate both tools' actual files, not just their summary records.
    for room in skill.ROOMS:
        for i in skill.SPLITS[split]:
            case = next(c for c in PLAN if c.room==room and c.init==i)
            scene.programs(case,base/'primary',base/'extra')


def rebuild(root,slot):
    import mujoco as mj
    s,c,r,route = reference()[slot]
    folder = root/f'prefix-{slot}'
    folder.mkdir()
    skill.save(folder/'attempt.json',dict(plan=HOLD,slot=slot,key=c.key))
    skill.admission.task_file(c.trial.scene,c.init,c.goal,folder)
    base = root/('transfer' if c.init else 'dev')
    plans = scene.programs(c,base/'primary',base/'extra')
    packets = []

    def fixed(raw):
        stage = len(packets)
        need(stage<2,'no authorization after the second hand-back')
        packets.append(packet_proof(slot,stage,raw))
        return dict(choice=route[stage],query=sha(raw),vector=None)

    env = pc.smoke.handover_from(c.trial,folder,None,scene.PROOF[c.room])
    try:
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        with mj.Renderer(model,height=256,width=256) as renderer:
            raw,log = sim.rollout(c,env,plans,fixed,folder,renderer,capture_handover=True)
    finally:
        env.close()
    packets.append(packet_proof(slot,2,raw))
    doc = dict(slot=slot,index=s['index'],request=c.key,checks=log,packets=packets)
    validate(slot,doc)
    with (root/'packets'/f"{s['index']:02d}.bin").open('xb') as stream:
        stream.write(raw)
    skill.save(folder/'verified.json',doc)
    print('VERIFIED',slot,flush=True)


def inspect(root,pilot):
    rows = []
    for split in (('dev',) if pilot else ('dev','transfer')):
        validate_tools(root,split)
    slots = PAIR if pilot else range(36)
    need({p.name for p in root.glob('prefix-*')}=={f'prefix-{j}' for j in slots},'unexpected prefix folders')
    for slot in slots:
        folder = root/f'prefix-{slot}'
        s,c,_,_ = reference()[slot]
        need(skill.read(folder/'attempt.json')==dict(plan=HOLD,slot=slot,key=c.key),'wrong attempt')
        rows.append(skill.read(folder/'verified.json'))
        packet_proof(slot,2,(root/'packets'/f"{s['index']:02d}.bin").read_bytes())
    need({p.name for p in (root/'packets').iterdir()}=={f"{r['index']:02d}.bin" for r in rows},'unexpected packet set')
    return summary(rows,pilot)


def run(mode,root,pin):
    pilot = mode=='pilot'
    if mode=='verify':
        doc = inspect(root,False)
        need(encode(doc)==encode(skill.read(root/'complete.json')) and
             encode(summary([doc['rows'][i] for i in PAIR],True))==encode(skill.read(root/'pilot.json')),
             'changed local receipt')
        return doc
    skill.verify_files(True)
    if pilot:
        root.mkdir()
        (root/'packets').mkdir()
    else:
        need(pin and encode(skill.read(root/'pilot.json',pin))==encode(inspect(root,True)),'unverified pilot')
    tools(root,'dev' if pilot else 'transfer')
    for slot in (PAIR if pilot else [i for i in range(36) if i not in PAIR]):
        rebuild(root,slot)
    doc = inspect(root,pilot)
    skill.save(root/('pilot.json' if pilot else 'complete.json'),doc)
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('pilot','finish','verify'))
    ap.add_argument('root',type=Path)
    ap.add_argument('--pin',help='SHA-256 of the verified pilot.json including the trailing LF')
    args = ap.parse_args()
    need((args.mode=='finish')==bool(args.pin),'--pin is required for finish only')
    report = run(args.mode,args.root.resolve(),args.pin)
    print(report['phase'],report['physical_prefixes'],sha(encode(report)+b'\n'))
