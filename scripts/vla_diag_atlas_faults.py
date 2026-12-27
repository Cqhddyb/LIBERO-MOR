"""AT05a: single-fault probes for the Atlas simulator. Never expose this object to a policy."""
from __future__ import annotations

from contextlib import contextmanager
import math
import numpy as np

CAM='agentview_image'
WRIST='robot0_eye_in_hand_image'
POS='robot0_eef_pos'
FINGERS='robot0_gripper_qpos'
QUAT='robot0_eef_quat'
CHANNEL={'external_patch':CAM,'wrist_stale':WRIST,'eef_y_stale':POS,'fingers_stale':FINGERS}
PHYSICS=('zero','shoulder','lateral_push')


def check(condition,why):
    if not condition:
        raise ValueError(why)


def active(tick):
    return 11<=tick<=16


class SensorFault:
    """Feed clean observations every control tick, including ticks without an inference call."""
    def __init__(self,mode,consumed,*,strength=1):
        check(mode in CHANNEL and type(strength) is int and strength in (0,1),'invalid sensor setting')
        self.allowed=frozenset(consumed)
        check(self.allowed <= {CAM,WRIST,POS,FINGERS,QUAT},'privileged channel')
        self.key=CHANNEL[mode]
        self.applicable=self.key in self.allowed
        self.mode,self.strength=mode,strength
        self.last_tick=0
        self.held=None
        self.modified=[]

    def advance(self,tick,obs):
        check(self.applicable,'NC: requested field is not consumed')
        check(type(tick) is int and tick==self.last_tick+1,'must advance on every tick')
        check(self.allowed.issubset(obs),'missing observation')
        # Never return privileged keys, or aliases to live simulation arrays.
        out={key:np.array(obs[key],copy=True) for key in sorted(self.allowed)}
        value=out[self.key]
        if self.key in (CAM,WRIST):
            check(value.dtype==np.uint8 and value.ndim==3 and value.shape[-1]==3 and min(value.shape[:2])>=4,
                  'expected HWC uint8')
        else:
            check(value.shape==((3,) if self.key==POS else (2,)) and value.dtype.kind=='f'
                  and np.isfinite(value).all(),'invalid state')
        if tick==10:
            self.held=value.copy()
        if self.strength and active(tick):
            check(self.held is not None and self.held.dtype==value.dtype and self.held.shape==value.shape,
                  'changed channel')
            if self.mode=='external_patch':
                h,w=value.shape[:2]
                value[h//4:3*h//4,w//4:3*w//4]=127
            elif self.mode=='eef_y_stale':
                value[1]=self.held[1]
            else:
                value[:]=self.held
            if not np.array_equal(obs[self.key],value):
                self.modified.append(tick)
        self.last_tick=tick
        return out


class PhysicsFault:
    """Bind to one native robosuite environment. Apply after OSC but before each MuJoCo step."""
    def __init__(self,native,mode,target,*,start=11,strength=1):
        check(type(start) is int and start>1 and type(strength) is int and strength in (0,1),
              'invalid physical window or dose')
        self.start,self.strength=start,strength
        check(mode in PHYSICS,'unknown physical fault')
        self.native,self.mode,self.target=native,mode,target
        m=native.sim.model._model
        self.d=native.sim.data._data
        self.bid=int(native.obj_body_id[target])
        self.mass=float(m.body_mass[self.bid])
        robot=native.robots[0]
        self.act=int(robot._ref_joint_actuator_indexes[1])
        self.pos=int(robot._ref_joint_pos_indexes[1])
        joint=int(m.actuator_trnid[self.act,0])
        check(self.mass>0 and math.isfinite(self.mass) and joint>=0 and int(m.jnt_qposadr[joint])==self.pos,
              'unmatched J2 actuator')
        self.nsub=int(native.control_timestep/native.model_timestep)
        check(self.nsub>0 and abs(self.nsub*native.model_timestep-.05)<1e-8,'expected 20 Hz')
        self.last_tick=0
        self.triggered=[]
        self.torques=[]
        self.forces=[]
        self.live=False

    @contextmanager
    def tick(self,tick):
        """Enclose exactly one native step. Restore both external forces and callback even on error."""
        check(type(tick) is int and tick==self.last_tick+1 and not self.live,'tick order')
        n=self.native
        previous=getattr(n,'_pre_action')
        existed='_pre_action' in vars(n)
        before=self.d.xfrc_applied[self.bid].copy()
        shoulder=self.mode=='shoulder' and self.start<=tick<self.start+6
        push=self.mode=='lateral_push' and tick==self.start
        force=-math.copysign(18.*self.mass,float(self.d.xpos[self.bid,1])) if push and self.strength else 0.
        count=0
        if push or shoulder:
            self.triggered.append(tick)
        def hook(action,policy_step=False):
            nonlocal count
            previous(action,policy_step)
            count+=1
            if shoulder:
                raw=self.d.ctrl.copy()
                adjusted=(.8 if self.strength else 1.)*float(raw[self.act])
                self.d.ctrl[self.act]=adjusted
                self.torques.append((float(raw[self.act]),float(self.d.ctrl[self.act])))
                raw[self.act]=adjusted
                check(np.array_equal(raw,self.d.ctrl),'non-J2 command changed')
            if push:
                self.d.xfrc_applied[self.bid,1]=before[1]+force
                self.forces.append(float(self.d.xfrc_applied[self.bid,1]-before[1]))
        self.live=True
        n._pre_action=hook
        try:
            yield
            check(count==self.nsub,'missed physics substep')
            self.last_tick=tick
        finally:
            if push:
                self.d.xfrc_applied[self.bid,:]=before
            if existed:
                n._pre_action=previous
            else:
                del n._pre_action
            self.live=False

    def stats(self):
        check(not self.live,'incomplete tick')
        return dict(mode=self.mode,substeps=self.nsub,ticks=self.last_tick,triggers=list(self.triggered),
                    J2_modulations=len(self.torques),max_abs_torque_delta_Nm=max((abs(a-b) for a,b in self.torques),default=0.),
                    max_abs_requested_Nm=max((abs(a) for a,b in self.torques),default=0.),
                    max_abs_sent_Nm=max((abs(b) for a,b in self.torques),default=0.),
                    push_substeps=len(self.forces),force_y_N=self.forces[0] if self.forces else 0.,
                    body_mass_kg=self.mass)
