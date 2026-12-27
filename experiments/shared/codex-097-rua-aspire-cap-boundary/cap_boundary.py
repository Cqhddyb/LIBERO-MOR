"""Offline regression against pinned NVlabs CapApi. No simulator, model or services."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
PIN = 'fa00f0ef2bc1d91d594b9aa502c22133c9f538f7'
for name in ('codex-090-rua-aspire-run-evidence-normalizer', 'codex-091-rua-aspire-diagnostic-card'):
    sys.path.insert(0, str(HERE.parent / name))
import aspire_run_evidence_normalizer as normalizer
import aspire_diagnostic_card as card
from aspire_host_condition_proxy import (AspireConditionProxy, ConditionConfig, ConditionRecorder,
                                         ProxyError, wrap_api)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def run(upstream: Path, tmp: Path):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(upstream), *args], text=True).strip()
    need(git('rev-parse', 'HEAD') == PIN, 'unexpected ASPIRE revision')
    need(not git('status', '--porcelain', '--', 'src/cap_harness'), 'modified harness')
    sys.path.insert(0, str(upstream / 'src'))
    from cap_harness import api, contracts as c
    need(Path(api.__file__).resolve() == (upstream/'src/cap_harness/api.py').resolve(), 'wrong harness loaded')
    pose = c.Pose(np.zeros(3), np.array([1, 0, 0, 0]), 'base')
    cam = c.CameraObservation(np.full((8, 8, 3), 255, np.uint8), np.ones((8, 8)), np.eye(3), 'cam', pose)
    state = c.RobotState(np.zeros(7), np.ones(7), pose, .5, 'base')
    instruction = c.TaskContext('test', 0, 'fixture', 'pick the red cube', 'test')
    obs = c.Observation({'cam': cam}, state, instruction)
    action = c.RobotAction({'primary': c.ArmCommand('joint_position', np.zeros(7), .7)})
    trajectory = c.Trajectory(np.zeros((2, 7)), .05, state.joint_names['primary'], 'fixture', False, state)

    class Fixture:
        embodiment = 'robosuite'
        def get_observation(self): return obs
        def get_task_context(self): return instruction
        def get_robot_state(self): return state
        def step(self, cmd):
            self.last = cmd
            return c.StepResult(True, observation=obs)
        def execute_trajectory(self, path):
            return c.ExecutionResult(True, 2, final_observation=obs)

    class Probe:
        def segment_text(self, camera, text):
            self.seen = camera
            return c.SegmentationSet(True, [c.Segmentation(camera.rgb[:, :, 0] != 0, text, 1., 'cam', 'cam')])

    # Reproduce the failure mode of wrapping the already-constructed API:
    # segment_text internally calls the original instance's get_observation.
    probe = Probe()
    unwrapped = api.CapApi(Fixture(), segmentation_provider=probe)
    config = ConditionConfig('vision_occlusion', 0, 'fixture')
    try:
        wrap_api(unwrapped, config, tmp/'outer')
    except ProxyError:
        pass
    else:
        raise ValueError('unsafe outer wrapper not rejected')
    outer = AspireConditionProxy(unwrapped, config, ConditionRecorder(config))
    outer.segment_text('cam', 'cube')
    need(np.array_equal(probe.seen.rgb, cam.rgb), 'negative control changed: review upstream')

    summary = []
    for name in ['clean', 'vision_occlusion', 'proprio_missing', 'language_paraphrase', 'execution_action_noise']:
        root = tmp / name
        config = ConditionConfig(name, 0, 'fixture', language_override='lift the red cube' if name.startswith('language_') else None)
        env = Fixture()
        adapter, recorder = wrap_api(env, config, root / 'host')
        core = api.CapApi(adapter, segmentation_provider=probe)
        front = core.get_observation('cam')
        core.segment_text('cam', 'cube')
        step = core.step(action)
        need(step.ok, str(step.error))
        observations = [front, step.observation]
        if name != 'execution_action_noise':
            result = core.execute_trajectory(trajectory)
            need(result.ok, str(result.error))
            observations.append(result.final_observation)
        else:
            try:
                adapter.execute_trajectory(trajectory)
            except ProxyError:
                pass
            else:
                raise ValueError('batched action intervention silently bypassed')
        expected = cam.rgb.copy()
        if name == 'vision_occlusion':
            expected[2:6, 2:6] = 0
        for view in [probe.seen, *(o.cameras['cam'] for o in observations)]:
            need(np.array_equal(view.rgb, expected) and np.array_equal(view.depth_m, cam.depth_m)
                 and np.array_equal(view.intrinsics, cam.intrinsics), 'tool/camera isolation failed')
        for current in [core.get_robot_state(), *(o.robot_state for o in observations)]:
            need(np.all(current.joint_velocities['primary'] == (0 if name == 'proprio_missing' else 1)), 'state leak')
        for ctx in [core.get_task_context(), *(o.task_context for o in observations)]:
            need(ctx.language == (config.language_override or instruction.language), 'instruction leak')
        cmd = env.last.arms['primary']
        need(cmd.gripper_position == .7 and bool(np.any(cmd.target)) == (name == 'execution_action_noise'), 'command drift')
        need(not any(e['details'].get('forwarded_previous_action') for e in recorder.events), 'spurious stale action')
        receipt, _ = recorder.write()
        # These files are test inputs only. Deliberately do not supply a physics checker or replay.
        (root/'behavior').mkdir()
        (root/'behavior/frozen-manifest.sha256').write_text('fixture only')
        for filename, data in [('plan', dict(protocol='transfer', phase='exam', scene='fixture', target='fixture', seed=0)),
                               ('report', dict(done=True, score=1)), ('model-usage', dict(by_source={}))]:
            (root/f'{filename}.json').write_text(json.dumps(data))
        normalized = normalizer.normalize_run(root, condition_receipt=receipt)
        normalizer.validate_receipt(normalized)
        need(normalized['status'] == 'ready_for_independent_checker', str(normalized['errors']))
        out = card.build_card(normalized)
        card.validate_card(out)
        need(not out['evidence_gates']['candidate_score_eligible'], 'fixture admitted')
        summary.append(dict(condition=name, host_events=len(recorder.events),
                            changes=normalized['condition']['changed_events'],
                            candidate_score_eligible=False))
    need(np.all(cam.rgb == 255), 'mutated source camera')
    return dict(experiment=HERE.name, upstream=PIN, upstream_tree=git('rev-parse', 'HEAD:src/cap_harness'),
                inputs='synthetic; pinned CapApi / contracts; fixture environment and segmentation provider',
                outer_wrapper_leaked_rgb=True, adapter_level_checks=summary,
                physical_trials=0, model_calls=0, model_scores=0, real_worker_tested=False)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--upstream', type=Path, required=True)
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    with TemporaryDirectory() as tmp:
        report = run(args.upstream.resolve(), Path(tmp))
    path = HERE/'boundary.json'
    if args.write:
        with path.open('x', encoding='utf8', newline='\n') as f:
            json.dump(report, f, indent=2, sort_keys=True)
            f.write('\n')
    need(json.loads(path.read_bytes()) == report, 'upstream behavior changed')
    print(json.dumps(report, indent=2))
