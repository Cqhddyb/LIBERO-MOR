"""Offline MolmoAct2-LIBERO adapter for the external Policy wire. No simulator or task IDs."""
import hashlib
import os
from pathlib import Path
import sys

INTERFACE = dict(name='MolmoAct2-LIBERO-external',revision='0d24a92bd1faf321ef497c3bbd5681af97c65aa2',
                 horizon=10,wrist=True,uses_language=True,uses_proprio=True)
SEED = 60500
RUNTIME = dict(python='3.10',numpy='1.26.4',torch='2.7.1+cu126',torchvision='0.22.1+cu126',
               transformers='5.3.0',tokenizers='0.22.2',huggingface_hub='1.33.0')
MULTI = Path(__file__).resolve().parents[1]/'experiments/shared/vla-diag-multimodel-and-pace'
PINS = {'expansion_contract.py':'f8593cb2fa2a6d5b379759a3b808176e5a6d9542f1fbea19e536bd9e8543a64a',
        'expansion_pins.json':'91a86249fbca6efa4e7ae07bd0d29b1a7d9809926cc974224ad0212c61234a99',
        'policy_ipc_worker.py':'3e07394d184b3e1fbf252a736f03f8be57e6a3db96d905e0456668973deb7231'}


def check_files():
    for name,digest in PINS.items():
        if hashlib.sha256((MULTI/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=digest:
            raise ValueError('Unexpected MolmoAct2 dependency: '+name)


class Policy:
    def __init__(self):
        check_files()
        sys.path.insert(0,str(MULTI))
        import numpy, torch, torchvision, transformers, tokenizers, huggingface_hub
        versions = dict(python='%s.%s'%sys.version_info[:2],numpy=numpy.__version__,torch=str(torch.__version__),
                        torchvision=torchvision.__version__,transformers=transformers.__version__,
                        tokenizers=tokenizers.__version__,huggingface_hub=huggingface_hub.__version__)
        if versions!=RUNTIME or torch.cuda.device_count()!=1 or os.environ.get('HF_HUB_OFFLINE')!='1':
            raise ValueError('Expected pinned offline runtime and one device')
        import expansion_contract, policy_ipc_worker
        for module in (expansion_contract,policy_ipc_worker):
            if Path(module.__file__).resolve()!=MULTI/(module.__name__+'.py'):
                raise ValueError('Unexpected backend import path')
        # The pinned backend verifies every snapshot file before loading checkpoint code.
        self.model = policy_ipc_worker._MolmoAct2WorkerBackend(os.environ['ATLAS_MOLMO'],dict(dtype='bfloat16'))
        if (self.model.revision,self.model.native_chunk_size,self.model.replan_horizon,self.model.num_steps,
            self.model.enable_cuda_graph,self.model.dtype)!=(INTERFACE['revision'],10,10,10,False,torch.bfloat16):
            raise ValueError('Native contract drift')

    def reset(self):
        self.model.reset(seed=SEED,suite='',task_name='',instruction='')

    def predict(self,obs):
        # The native backend owns the RGB flips, state8 conversion and actuator saturation.
        return self.model.predict_replan_chunk(obs['agentview_image'],obs['robot0_eye_in_hand_image'],
              obs['robot0_eef_pos'],obs['robot0_eef_quat'],obs['robot0_gripper_qpos'],obs['instruction'])
