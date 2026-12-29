"""Isolated CPU check of masking and loss gradients. No model, weights or real sensor inputs."""
import os

import train255 as t


def check():
    import torch
    t.require(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and torch.cuda.device_count() == 0, 'requires CPU')
    batch = t.pilot(0)
    class Demo:
        keys = []
        @staticmethod
        def batch(indices, pre):
            mask = torch.arange(50)[None,:] + torch.tensor([j for i,j in indices])[:,None] >= 235
            return {'actions_id_pad':mask}
    mask = t.Prefix(Demo()).batch(batch,None)['actions_id_pad']
    for accumulation in (1,2):
        errors = torch.ones((8,50,32),requires_grad=True)
        scaled = (errors * ~mask[:,:,None]).mean() * (50/10)
        (scaled/accumulation).backward()
        grad = errors.grad
        t.require(t.check_grad(grad,batch,accumulation) == [10,10,10,5,5,10,10,10], 'partial prefix')
        for variant in ('future','padded','missing','negative','scale'):
            bad = grad.clone()
            if variant == 'future':
                bad[0,10,0] = 1
            elif variant == 'padded':
                bad[3,5,0] = 1
            elif variant == 'missing':
                bad[0,9,31] = 0
            elif variant == 'negative':
                bad.neg_()
            else:
                bad.mul_(0.2)
            try:
                t.check_grad(bad,batch,accumulation)
            except ValueError:
                continue
            raise ValueError('admitted '+variant)
    print('cpu-mask 2 10')


if __name__ == '__main__':
    check()
