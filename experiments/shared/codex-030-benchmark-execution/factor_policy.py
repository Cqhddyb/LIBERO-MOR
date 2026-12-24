"""Trusted, isolated evaluation adapter. Only two camera frames, pose and prompt are accepted."""
import os
from pathlib import Path
import re
import sys

from factor_model import BACKBONE, install, load, sdpa
from factor_integrity import digest_file, require
from smolvla_external import INTERFACE as BASE, Policy as BasePolicy

ROUTE = os.environ['DIAG_ROUTE']
WEIGHTS = os.environ['DIAG_SHA256']
require(ROUTE in ('A0','A1') and re.fullmatch('[a-f0-9]{64}', WEIGHTS), 'Policy identity')
INTERFACE = dict(BASE, name='SmolVLA-dev-' + ROUTE, revision=WEIGHTS)


class Policy(BasePolicy):
    def __init__(self):
        from safetensors.torch import load_model
        base = Path(os.environ['SMOLVLA_LIBERO']).resolve(strict=True)
        self.model, self.pre, self.post = load(base)
        self.model.float()
        if 'DIAG_SNAPSHOT' in os.environ:
            file = Path(os.environ['DIAG_SNAPSHOT'])
            require(WEIGHTS != BACKBONE['model.safetensors'] and digest_file(file) == WEIGHTS, 'Wrong snapshot')
            missing, extra = load_model(self.model, str(file), strict=True, device='cpu')
            require(not missing and not extra, 'Incomplete snapshot')
        else:
            require(WEIGHTS == BACKBONE['model.safetensors'], 'Missing weights')
        sdpa(self.model)
        install(self.model, ROUTE)
        self.model.eval()
        require(not set(sys.modules).intersection({'oracle','audit','dev_home','factor_train','dev_collect',
                                                   'auditable_verifier', 'factor_eval'}), 'Evaluator in worker')
