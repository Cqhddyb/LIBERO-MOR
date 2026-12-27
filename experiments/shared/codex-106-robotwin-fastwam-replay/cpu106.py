"""Process-local no-render preflight for the pinned RoboTwin lift_pot setup. No model calls."""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import importlib.metadata as md
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from archive106 import encode, need, sha

REV='11702113eb0ef07d57222e2de88770d020b925c5'
XPOLICY='e17e8b0934d193374a1aa16d90c9f0c64ca46d2e'
FILES={
    'envs/lift_pot.py':'347e06f3f9f82b1bc35882671bbbdea50b6e3c77fff0f7fb4449b024875402eb',
    'envs/_base_task.py':'ef2784670e207aec2c20a148ec6e9b826dec5701aa6c099af6df50bed95c83a1',
    'envs/utils/create_actor.py':'6bababee8e70da2460b2bbf47d3b5fbb20ccf73368782a7be596a63c962dce6d',
    'envs/camera/camera.py':'e4d17e99c8a68f44a12bef248a2164f52206efeaf24168172b778cc1e32832dd',
    'envs/robot/planner.py':'f1012345542483f4cfbac64880a266b7ee0d4a64362d5ec6fd6985ed9c34b564',
    'envs/robot/robot.py':'f8e5047363f456e07995f3dcd74419edd26f632947b961213123ef1c200b53ae',
    'scripts/eval_policy_xpolicylab.py':'d3d1e23ffb52e29677699377a9b1dd44fa39f277504f3a6aa60452abc4a83287',
    'env_cfg/task_config/demo_clean.yml':'3acfcd508078a51e3a48fd7e2f6e61c1b9a6ced0cc44dedd149b55114248e2ab',
    '.deps/sapien/wrapper/urdf_loader.py':'eabba86fe7d244ce8d469010f96914010a8883ea5835c86a8bc58be310510683',
}
VERSIONS=dict(sapien='3.0.0b1',mplib='0.2.1',numpy='1.26.4',toppra='0.6.11')


def precheck(root):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not os.environ.get('DISPLAY') and
         os.environ.get('VK_ICD_FILENAMES')==os.environ.get('VK_DRIVER_FILES')=='/dev/null','require CPU and disabled Vulkan')
    need(not {'torch','curobo','sapien','envs'}.intersection(sys.modules),'use a fresh interpreter')
    for path,rev in ((root,REV),(root/'XPolicyLab',XPOLICY)):
        need(subprocess.check_output(['git','-C',str(path),'rev-parse','HEAD'],text=True).strip()==rev,'wrong checkout')
    for name,pin in FILES.items():
        need(sha((root/name).read_bytes())==pin,'wrong source '+name)
    need(sys.version_info[:2]==(3,11) and {p:md.version(p) for p in VERSIONS}==VERSIONS,'runtime mismatch')


def cpu_planner(root):
    # Import upstream MPLib without optional cuRobo: even importing its motion
    # planner constructs CUDA tensors. Only the gripper ramp is used in reset.
    import envs
    sys.modules['curobo']=None
    name='envs.robot.planner'
    source=importlib.util.spec_from_file_location(name,root/'envs/robot/planner.py')
    module=importlib.util.module_from_spec(source)
    sys.modules[name]=module
    log=io.StringIO()
    with redirect_stdout(log),redirect_stderr(log):
        source.loader.exec_module(module)
    need('ModuleNotFoundError' in log.getvalue() and 'curobo' in log.getvalue() and
         not hasattr(module,'CuroboPlanner'),'unexpected optional planner import')

    class ResetGripperOnly:
        def __init__(self,*args,**kwargs):
            pass
        # Same 200-sample linear gripper ramp as the original setup. No IK.
        plan_grippers=module.MplibPlanner.plan_grippers

    module.CuroboPlanner=ResetGripperOnly


def build(root):
    root=root.resolve(strict=True)
    precheck(root)
    os.chdir(root)
    sys.path.insert(0,str(root))
    import sapien
    import torch
    from sapien.wrapper.urdf_loader import URDFLoader
    from sapien.wrapper.actor_builder import ActorBuilder
    need(Path(sys.modules[URDFLoader.__module__].__file__).resolve()==root/'.deps/sapien/wrapper/urdf_loader.py',
         'different URDF loader')
    cpu_planner(root)
    from envs.lift_pot import lift_pot
    from envs.camera import Camera
    # envs.utils also exports a function called create_actor. Bind the module.
    create_actor=importlib.import_module('envs.utils.create_actor')
    from envs import _base_task
    need(_base_task.create_box is create_actor.create_box, 'wall builder drift')
    from scripts.eval_policy_xpolicylab import load_task_args

    def static_box(scene,pose,half_size,**kw):
        need(kw['is_static'] and kw['texture_id'] is None and kw['name']=='wall','unexpected actor')
        scene,pose=create_actor.preprocess(scene,pose)
        e=sapien.Entity()
        e.set_name(kw['name'])
        e.set_pose(pose)
        body=sapien.physx.PhysxRigidStaticComponent()
        body.attach(sapien.physx.PhysxCollisionShapeBox(half_size=half_size,material=scene.default_physical_material))
        e.add_component(body)
        e.set_pose(pose)
        scene.add_entity(e)
        return e

    create_actor.create_entity_box=static_box
    ActorBuilder.add_box_visual=lambda self,*args,**kwargs:self
    build_link=URDFLoader._build_link
    def collision_only(loader,link,builder):
        class PhysicsLink:
            visuals=()
            def __getattr__(self,attr):
                return getattr(link,attr)
        return build_link(loader,PhysicsLink(),builder)
    URDFLoader._build_link=collision_only

    class NoRender(lift_pot):
        def setup_scene(self,**kwargs):
            need(not kwargs and not self.render_freq and not self.random_light,'unexpected setup')
            self.scene=sapien.Scene([sapien.physx.PhysxCpuSystem()])
            self.scene.set_timestep(1/250)
            self.scene.add_ground(0,render=False)
            self.scene.default_physical_material=self.scene.create_physical_material(.5,.5,0)

        def load_camera(self,**kwargs):
            # Execute the camera setup's RNG draws without allocating visual components.
            def camera(**kwargs):
                return SimpleNamespace(entity=SimpleNamespace(set_pose=lambda p:None))
            self.cameras=Camera(bias=self.table_z_bias,random_head_camera_dis=self.random_head_camera_dis,**kwargs)
            self.cameras.load_camera(SimpleNamespace(add_camera=camera))
            self.scene.step()

        def _update_render(self):
            pass

        def get_obs(self):
            # Only called for video after early termination; qpos inputs come from the archive.
            return {}

    cfg,emb=load_task_args(dict(task_name='lift_pot',policy_name='FastWAM',task_config='demo_clean'))
    need(cfg['embodiment']==['aloha-agilex'] and cfg['render_freq']==0,'wrong embodiment')
    cfg.update(eval_mode=True,eval_video_log=False,save_data=False)
    task=NoRender()
    task.setup_demo(now_ep_num=0,seed=100000,is_test=True,**cfg)
    need(not torch.cuda.is_initialized() and isinstance(task.scene.physx_system,sapien.physx.PhysxCpuSystem)
         and task.take_action_cnt==0 and not task.eval_success,'unexpected physical initialisation')
    need(callable(task.robot.left_mplib_planner.TOPP) and callable(task.robot.right_mplib_planner.TOPP),'missing TOPP')
    return task


def snapshot(task):
    pose=task.pot.get_pose()
    xyz=lambda x:[float(a) for a in x[:3]]
    return dict(pot_pose=dict(p=xyz(pose.p),q=[float(x) for x in pose.q]),
                left_tcp_xyz=xyz(task.robot.get_left_tcp_pose()),right_tcp_xyz=xyz(task.robot.get_right_tcp_pose()),
                left_contact_xyz=xyz(task.pot.get_contact_point(0)),right_contact_xyz=xyz(task.pot.get_contact_point(1)),
                scene_contact_count=len(task.scene.get_contacts()))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    args=ap.parse_args()
    task=build(args.root)
    print('PREFLIGHT',encode(dict(seed=100000,setup=sha(encode(snapshot(task))),actions=task.take_action_cnt,
                                  model_id=int(task.model_id),versions=VERSIONS,source=sha(encode(FILES)))).decode())
