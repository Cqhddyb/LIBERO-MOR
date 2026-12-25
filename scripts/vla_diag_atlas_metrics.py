"""Atlas transfer: add process quality and observed runtime without changing legacy SR.

Evaluator side only. Coordinates are metres. A pose is xyz and the world-up vector
expressed in that object's local frame (row 2 of its body-to-world rotation).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
import sys
import time

import numpy as np

import vla_diag_atlas as bank

CORE = Path(__file__).resolve().parents[1]/'experiments/shared/vla-diag-four-suite-core-probes'
sys.path.insert(0,str(CORE))
from auditable_verifier import score_episode_events

VERSION = 'atlas-process-v1'


def need(condition, why):
    if not condition:
        raise ValueError(why)


def _episodes(values):
    """On/off confirmations need 3 consecutive samples; zero is neither on nor off."""
    active=False
    streak=0
    starts=[]
    for tick, value in enumerate(values,1):
        streak=streak+1 if (value<0 if active else value>0) else 0
        if streak==3:
            active=not active
            if active:
                starts.append(tick)
            streak=0
    return starts


def _union(intervals, begin, end):
    out=[]
    for a,b in sorted(intervals):
        if a>=end or b<=begin:
            continue
        lo,hi=max(a,begin),min(b,end)
        if out and lo<=out[-1][1]:
            out[-1]=(out[-1][0],max(hi,out[-1][1]))
        else:
            out.append((lo,hi))
    return out


def _duration(segments):
    return sum(b-a for a,b in segments)


def clock_report(clock, horizon, first):
    """Use one monotonic timebase. A prefix charges in-flight time but not a partial latency sample."""
    if clock is None:
        return None
    need(isinstance(clock,Mapping) and set(clock)=={'wall_ns','sim_s','requests_ns','blocked_ns'},'clock fields')
    wall=clock['wall_ns']
    sim=clock['sim_s']
    need(len(wall)==len(sim)==horizon+1 and all(type(t) is int and t>=0 for t in wall)
         and all(a<b for a,b in zip(wall,wall[1:])), 'wall sample order')
    need(all(type(t) in (int,float) and np.isfinite(t) for t in sim)
         and np.allclose(np.diff(sim),.05,rtol=0,atol=1e-7), '20 Hz simulator sample order')
    calls=clock['requests_ns']
    blocked=clock['blocked_ns']
    for spans in (calls,blocked):
        need(isinstance(spans,(tuple,list)),'missing clock intervals')
        for a,b in spans:
            need(type(a) is int and type(b) is int and wall[0]<=a<b<=wall[-1], 'unbounded span')
    active=_union(calls,wall[0],wall[-1])
    need(all(any(a<=x and y<=b for a,b in active) for x,y in blocked), 'wait outside a request')

    def window(t):
        need(type(t) is int and 1<=t<=horizon, 'invalid completion tick')
        start,end=wall[0],wall[t]
        elapsed=(end-start)/1e9
        simulation=sim[t]-sim[0]
        busy=_duration(_union(calls,start,end))
        waiting=_duration(_union(blocked,start,end))
        finished=[b-a for a,b in calls if b<=end]
        quantiles=[float(x)/1e6 for x in np.percentile(finished,[50,95])] if finished else [None,None]
        return dict(ticks=t,wall_s=elapsed,sim_s=simulation,wall_minus_sim_s=elapsed-simulation,
                    sim_per_wall=simulation/elapsed,request_union_s=busy/1e9,blocked_s=waiting/1e9,
                    nonblocking_inflight_s=(busy-waiting)/1e9,
                    request_sum_s=sum(min(b,end)-a for a,b in calls if a<end)/1e9,
                    complete_calls=len(finished),inflight_calls=sum(a<end<b for a,b in calls),
                    p50_ms=quantiles[0],p95_ms=quantiles[1])
    return dict(full=window(horizon),first_strict=window(first) if first is not None else None)


@dataclass
class EpisodeClock:
    """Mark once at handover and after each control tick, excluding reset, warmup and replay."""
    wall_ns: list = field(default_factory=list)
    sim_s: list = field(default_factory=list)
    requests_ns: list = field(default_factory=list)
    blocked_ns: list = field(default_factory=list)

    def mark(self,sim_time):
        self.wall_ns.append(time.perf_counter_ns())
        self.sim_s.append(float(sim_time))

    def synchronous(self,call,*args,**kwargs):
        # The callable must return only after the reply is available on the CPU.
        start=time.perf_counter_ns()
        result=call(*args,**kwargs)
        interval=(start,time.perf_counter_ns())
        self.requests_ns.append(interval)
        self.blocked_ns.append(interval)
        return result

    def fields(self):
        return {k:list(v) for k,v in vars(self).items()}


def _collateral(others, poses, robot_touch, fingers, horizon, monitored):
    if poses is None or robot_touch is None:
        return None
    need(len(robot_touch)==horizon and set(poses)==monitored, 'incomplete robot contacts or poses')
    frames=[]
    for touch,mask in zip(robot_touch,fingers,strict=True):
        need(isinstance(touch,(list,tuple,set,frozenset)) and len(set(touch))==len(touch)
             and set(mask)<=set(touch)<=monitored, 'contact coverage')
        frames.append(set(touch)&others)
    info={}
    for name in sorted(monitored):
        a=np.asarray(poses[name])
        need(a.shape==(horizon+1,6) and a.dtype.kind in 'iuf' and np.isfinite(a).all(), 'body samples')
        a=a.astype(np.float64)
        axis=a[:,3:]
        norms=np.linalg.norm(axis,axis=1,keepdims=True)
        need(np.allclose(norms,1,rtol=0,atol=1e-5),'local gravity axis')
        if name not in others:
            continue
        axis=axis/norms
        mm=float(1000*np.max(np.linalg.norm(a[:,:3]-a[0,:3],axis=1)))
        deg=float(np.max(np.degrees(np.arccos(np.clip(axis@axis[0],-1.,1.)))))
        info[name]=dict(max_mm=mm,max_deg=deg,contact_ticks=sum(name in f for f in frames),
                        within_limits=mm<=10+1e-9 and deg<=10+1e-9)
    ticks=sum(bool(f) for f in frames)
    return dict(by_body=info,contact_ticks=ticks,
                minimal_effect=ticks<=2 and all(v['within_limits'] for v in info.values()))


def score(scene_id, goal, *, horizon, goal_met, fingers, executed_gripper,
          poses=None, robot_touch=None, clock=None):
    """Score a determinate request over the full registered horizon, not a success-truncated path."""
    need(scene_id in bank.SCENES, 'unknown scene')
    scene=bank.SCENES[scene_id]
    assignments=scene.assignments(goal)
    targets={bank.inst(t) for t,_ in assignments}
    receivers={bank.inst(r) for _,r in assignments}
    monitored=set(map(bank.inst,scene.objects))
    need(type(horizon) is int and horizon>=10 and len(goal_met)==len(fingers)==len(executed_gripper)==horizon,
         'incomplete horizon')
    need(all(type(b) is bool for b in goal_met),'no missing goals')
    need(all(isinstance(m,Mapping) and set(m)<=monitored for m in fingers),'unexpected finger contact')
    need(all(type(v) in (int,float) and -1<=v<=1 for v in executed_gripper), 'executed gripper range')
    legacy=score_episode_events(goal_met,fingers,primary_targets=sorted(targets),allowed_receivers=sorted(receivers))
    close=_episodes(executed_gripper)
    grips={t:_episodes(1 if mask.get(t)==3 else -1 for mask in fingers) for t in sorted(targets)}
    retry=len(close)>len(targets)
    regrasp=any(len(starts)>1 for starts in grips.values())
    collateral=_collateral(monitored-targets-receivers,poses,robot_touch,fingers,horizon,monitored)
    released=not any(set(m)&targets for m in fingers[-10:])
    quality=None
    if collateral is not None:
        tolerant=bool(legacy['goal_maintained'] and released and collateral['minimal_effect'])
        brush=collateral['contact_ticks']>0 and collateral['minimal_effect']
        first=bool(tolerant and legacy['strict'] and not brush and len(close)==len(targets)
                   and all(len(starts)==1 for starts in grips.values()))
        quality=dict(tolerant=tolerant,first_pass=first,non_first_pass=tolerant and not first,
                     with_extra_close=tolerant and retry,with_regrasp=tolerant and regrasp,
                     with_light_contact=tolerant and brush,
                     other_non_first=tolerant and not (first or retry or regrasp or brush))
    return dict(protocol=VERSION,terminal=legacy,stable_grips=grips,close_segments=close,
                extra_close=retry,regrasp=regrasp,targets_released=released,collateral=collateral,
                quality=quality,clock=clock_report(clock,horizon,legacy['strict_first']))


class TransferRecorder:
    """Private MuJoCo observer. Never place this object or its fields in the policy process."""
    def __init__(self, env, scene_id, goal, horizon):
        from auditable_verifier import FourSuiteFingerMonitor
        scene=bank.SCENES[scene_id]
        native=env.env
        self.scene_id,self.goal,self.horizon=scene_id,goal,horizon
        self.atoms=scene.detail(goal)['predicates']
        self.native=native
        self.monitor=FourSuiteFingerMonitor(env)
        self.m,self.d=self.monitor.m,self.monitor.d
        names=set(map(bank.inst,scene.objects))
        need(len(native.robots)==1 and names==set(native.objects_dict)==set(self.monitor.body_to_instance.values()),
             'monitor must cover every declared body')
        self.bodies={n:native.obj_body_id[n] for n in sorted(names)}
        root=self.m.body(native.robots[0].robot_model.root_body).id
        self.robot={root}
        for b in range(1,self.m.nbody):
            if int(self.m.body_parentid[b]) in self.robot:
                self.robot.add(b)
        need(root>0 and self.monitor.finger_geoms and all(int(self.m.geom_bodyid[g]) in self.robot
             for g in self.monitor.finger_geoms),'robot contact tree')
        self.poses={n:[] for n in self.bodies}
        self.robot_touch=[]
        self.fingers=[]
        self.satisfied=[]
        self.gripper=[]
        self.clock=EpisodeClock()
        self._poses()
        self.clock.mark(self.d.time)

    def _poses(self):
        for name,b in self.bodies.items():
            self.poses[name].append(self.d.xpos[b].tolist()+self.d.xmat[b].reshape(3,3)[2].tolist())

    def tick(self,executed_gripper):
        need(len(self.gripper)<self.horizon,'over budget')
        self.gripper.append(float(executed_gripper))
        self._poses()
        self.fingers.append(self.monitor.observe(len(self.gripper))[0])
        self.satisfied.append(all(self.native._eval_predicate(a) for a in self.atoms))
        touch=set()
        for g1,g2 in self.d.contact.geom[:self.d.ncon]:
            a,b=int(self.m.geom_bodyid[g1]),int(self.m.geom_bodyid[g2])
            for u,v in ((a,b),(b,a)):
                if u in self.robot and v in self.monitor.body_to_instance:
                    touch.add(self.monitor.body_to_instance[v])
        self.robot_touch.append(sorted(touch))
        self.clock.mark(self.d.time)

    def finish(self):
        return score(self.scene_id,self.goal,horizon=self.horizon,goal_met=self.satisfied,
                     fingers=self.fingers,executed_gripper=self.gripper,poses=self.poses,
                     robot_touch=self.robot_touch,clock=self.clock.fields())
