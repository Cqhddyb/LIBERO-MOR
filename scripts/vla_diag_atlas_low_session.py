"""Opt-in low-workspace trials: bind real task IDs and resets, reuse only the scoring vocabulary."""
from __future__ import annotations

from dataclasses import dataclass
import math

import vla_diag_atlas as bank
import vla_diag_atlas_admission as admission
import vla_diag_atlas_breadth as breadth
import vla_diag_atlas_components as components
import vla_diag_atlas_low as low
from vla_diag_atlas_metrics import need
from vla_diag_atlas_session import Trial


@dataclass(frozen=True)
class LowTrial(Trial):
    def __post_init__(self):
        need(self.scene_id in low.SCENES and type(self.init) is int and self.init == 0 and
             self.goal in bank.ASSIGNMENTS and self.condition == 'clean', 'unregistered low trial')

    @property
    def scene(self):
        return low.SCENES[self.scene_id]

    @property
    def recorder_scene_id(self):
        # The frozen recorder resolves body names and predicates through the AT01 vocabulary.
        # It observes the low environment. Never construct a Trial with this vocabulary key.
        s = self.scene
        room = {'basket':'main', 'wooden_tray':'kitchen'}[s.receiver]
        vocab = bank.SCENES['--'.join((room,s.a,s.b))]
        need(s.id != vocab.id and s.objects == vocab.objects and
             all(s.detail(k) == vocab.detail(k) and s.assignments(k) == vocab.assignments(k)
                 for k in bank.ASSIGNMENTS), 'incompatible predicate vocabulary')
        return vocab.id

    @property
    def budget(self):
        return components.SINGLE if self.goal in components.ATOMS else components.DUAL


def handover(trial, folder, egl, proof):
    """Use a previously qualified low reset. The owning panel must bind proof to admission."""
    s = trial.scene
    meta,_ = s.compile(trial.init,trial.goal)
    need(type(trial) is LowTrial and (s.id,meta['start_id'],meta['seed']) ==
         (proof['scene'],proof['start'],proof['seed']), 'incorrect handover identity')
    path,seed = admission.task_file(s,trial.init,trial.goal,folder,existing=egl is None)
    need(seed == proof['seed'] and admission.sha(path.read_bytes()) == meta['bddl_sha256'], 'task file drift')
    cam = admission.camera
    cam.seed(seed)
    env = cam.make_deterministic_env(str(path),use_camera=egl is not None,gpu_id=egl if egl is not None else 0)
    try:
        reset = cam.observe(env,s,seed)
        need(cam.passed(reset) and reset['trace'] == proof['trace'] and reset['end'] == proof['end'] and
             abs(float(env.env.workspace_offset[2])-proof['offset']) < 1e-6, 'actual low reset drift')
        if egl is not None:
            need(admission.pictures(env) == proof['rgb'] and env.sim.model._model.vis.quality.offsamples == 0,
                 'unexpected camera pair')
        return env
    except BaseException:
        env.close()
        raise


def validate(trial, row, identity, horizon):
    """Recount a clean result with its actual BDDL, not an AT01 proxy."""
    need(type(trial) is LowTrial and type(horizon) is int and 1 <= horizon <= trial.budget, 'bad trial or chunk')
    flags = breadth.checked_trial(trial,row,trial.budget,identity)
    online = row['online']
    need(set(online) == {'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'},
         'wrong online receipt')
    a,b = online['worker_ms_p50_p95']
    need(type(a) is type(b) is float and 0 < a <= b and math.isfinite(b), 'missing worker latencies')
    return components.validate_events(trial,trial.budget,row,horizon,flags)
