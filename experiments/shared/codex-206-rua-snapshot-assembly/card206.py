"""Recount snapshot assembly from authorized sensor commitments, optionally validating private buffers."""
import argparse
from collections import Counter
from functools import lru_cache
from itertools import permutations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-204-rua-episode-memory'))
from card204 import SOURCE,old,need,save,read,encode,pin
from vla_diag_rua_snapshot import Snapshot,Stamp,Selection

CAMERAS = tuple(old.capture.sensor.CAMERAS)
CHANNELS = (*CAMERAS,'opening')
PROFILE = old.VERSION+':front-wrist-opening'
TIMES = (220,240)
ORDERS = ('current','old_rgb','old_opening','old_both')
SCHEDULES = ((0,0,0),(20,20,0),(0,0,20),(20,20,20))


@lru_cache(None)
def spec():
    source,_ = old.frozen()
    need(pin(source)==SOURCE and CHANNELS==('agentview','robot0_eye_in_hand','opening') and
         [(old.AGES[k][0],)*2+(old.AGES[k][1],) for k in ORDERS]==list(SCHEDULES),'changed source contract')
    rows = []
    for case,cell in zip(old.room.PLAN,source['cells'],strict=True):
        g,views = old.sensors(case)
        need(g==cell['group'] and case.key==cell['condition'],'changed episode')
        refs = []
        for arm in ORDERS:
            key,_,rgb = old.select(case,views,arm)
            need(key==cell['refs'][arm] and source['inputs'][key]['rgb']==rgb,'changed reference packet')
            opening = views[240-old.AGES[arm][1]]['opening']
            refs.append([*rgb,pin(opening)])
        rows.append(dict(group=g,episode=case.key,expected=refs))
    rows.sort(key=lambda r:r['group'])
    need([x['group'] for x in rows]==[i//2 for i in range(40)] and len({x['episode'] for x in rows})==40,
         'different pairs')
    return dict(source=SOURCE,profile=PROFILE,channels=list(CHANNELS),orders=list(ORDERS),schedules=list(SCHEDULES),
                arrivals_per_history=720,missing_per_history=360,histories=rows)


def locked():
    roster = read(HERE/'registration.json')
    need(encode(spec())==encode(roster),'different input commitments')
    return roster


def buffers(record,images):
    # Only use independently verified, post-intervention public channels from 171.
    case, = [c for c in old.room.PLAN if c.key==record['episode']]
    _,views = old.sensors(case)
    out = []
    for t in TIMES:
        v = views[t]
        rgb = images[old.tree.pixel_id(v['rgb'])]
        old.tree.validate_pixels(rgb,v['rgb'])
        out.extend((rgb[:old.tree.SIZE],rgb[old.tree.SIZE:],encode(v['opening'])))
    return out


def history(record,images=None):
    name = record['episode']
    # Tick 220 is the all-old contract, tick 240 the all-current one.
    stamps = tuple(Stamp(name,PROFILE,sensor,t,digest) for t,ref in zip(TIMES,(3,0),strict=True)
                   for sensor,digest in zip(CHANNELS,record['expected'][ref],strict=True))
    complete = Snapshot(name,PROFILE,240,CHANNELS,(0,20),SCHEDULES)
    current = Snapshot(name,PROFILE,240,CHANNELS,(0,20))
    expected = tuple(Selection((),tuple(Stamp(name,PROFILE,s,240-age,h) for s,age,h in
               zip(CHANNELS,ages,ref,strict=True))) for ages,ref in zip(SCHEDULES,record['expected'],strict=True))
    data = None if images is None else dict(zip(stamps,buffers(record,images),strict=True))
    counts = Counter()
    for drop in (None,*CHANNELS):
        events = tuple(s for s in stamps if not (s.tick==240 and s.sensor==drop))
        rule = complete if drop is None else current
        target = expected if drop is None else (Selection((drop,),None),)
        wanted = None if data is None else tuple(None if v.missing else tuple(data[i] for i in v.stamps) for v in target)
        for seq in permutations(events):
            if data is None:
                actual = rule.select(seq)
            else:
                result = rule.assemble((s,data[s]) for s in seq)
                actual = tuple(v for v,_ in result)
                need(tuple(payload for _,payload in result)==wanted,'unexpected sensor bytes or partial release')
            need(actual==target,'wrong time, channel, order or coverage')
            last = {s.sensor:s for s in seq}
            prefix = 'full_' if drop is None else 'drop_'
            counts[prefix+'orders'] += 1
            counts[prefix+'last_stale'] += any(v.tick<240 for v in last.values())
            counts[prefix+'last_split_cameras'] += last[CAMERAS[0]].tick!=last[CAMERAS[1]].tick
            # In dropout controls this comparison uses the pre-drop reference, never the worker.
            changed = any(last[s].digest!=v.digest for s,v in zip(CHANNELS,expected[0].stamps,strict=True))
            counts[prefix+'last_bytes_different'] += changed
            counts[prefix+'last_stale_equal_bytes'] += not changed and any(v.tick<240 for v in last.values())
            if drop is None:
                counts['scheduled_matches'] += len(actual)
            else:
                counts['withheld_'+drop] += 1
    need(counts['full_orders']==720 and counts['drop_orders']==360 and counts['scheduled_matches']==2880 and
         all(counts['withheld_'+s]==120 for s in CHANNELS),'incomplete enumeration')
    return dict(episode=name,counts=dict(counts))


def block(stage,images=None):
    need(stage in ('pilot','rest'),'invalid stage')
    r = locked()
    subset = r['histories'][:2] if stage=='pilot' else r['histories'][2:]
    return dict(roster=pin(r),results=[history(v,images) for v in subset])


def verify(stage):
    report = read(HERE/(stage+'.json'))
    need(encode(report)==encode(block(stage)),'different snapshot counts')
    return report


def collect(stage,archive,earlier,pilot):
    dest = HERE/(stage+'.json')
    need(not dest.exists() and archive and earlier,'new output and both original stores required')
    if stage=='rest':
        need(pin(verify('pilot'))==pilot,'unverified pilot')
    else:
        need(pilot is None,'unexpected pilot')
    result = block(stage,old.images((archive,earlier)))
    need(encode(result)==encode(block(stage)),'private byte and public metadata differ')
    save(dest,result)
    print(stage,pin(result))


def check(write=False):
    parts = {stage:verify(stage) for stage in ('pilot','rest')}
    counts = Counter()
    for part in parts.values():
        for row in part['results']:
            counts.update(row['counts'])
    card = dict(source=SOURCE,roster=pin(locked()),bindings={k:pin(v) for k,v in parts.items()},
                pairs=20,histories=40,counts=dict(counts),new_robot_episodes=0,new_policy_calls=0)
    if write:
        save(HERE/'card.json',card)
    need(encode(read(HERE/'card.json'))==encode(card),'snapshot card drift')
    return card


def display(card):
    n = card['counts']
    print('206 | enumerated delivery orders only | complete',n['full_orders'],'| matched schedules',n['scheduled_matches'],
          '| partial packets withheld',n['drop_orders'],'| last-write stale (complete)',n['full_last_stale'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--collect',choices=('pilot','rest'))
    mode.add_argument('--write',action='store_true')
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--earlier',type=Path)
    ap.add_argument('--pilot')
    a = ap.parse_args()
    if a.freeze:
        save(HERE/'registration.json',spec())
        print(pin(locked()))
    elif a.collect:
        collect(a.collect,a.archive,a.earlier,a.pilot)
    else:
        card = check(a.write)
        print(pin(card))
        display(card)
