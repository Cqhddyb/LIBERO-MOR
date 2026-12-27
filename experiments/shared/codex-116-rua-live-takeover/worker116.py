"""Trusted local policy: data only. Authorities are allocated by the evaluator."""
KEYS = ('view/front/rgb', 'view/wrist/rgb', 'view/description')


class BasePolicy:
    def __init__(self, api):
        self.api = api


class Policy(BasePolicy):
    async def handshake(self):
        if self.api.phase != 'exam' or self.api.remaining_steps != 280:
            raise ValueError('unexpected exam allocation')
        return KEYS

    async def interact(self):
        for stage, steps in enumerate((140,100,40,0)):
            obs = await self.api.read(KEYS, encoded=True, capture_ref=True)
            items = obs.result['items']
            images = [obs.attachments[items[k]['index']] for k in KEYS[:2]]
            meta = items[KEYS[2]]['value']
            if meta['stage'] != stage:
                raise ValueError('observation out of order')
            answer = (await self.api.model.call(images=images, meta=meta)).result
            word = answer['choice']
            if not steps:
                if word == 'DONE':
                    await self.api.done()
                elif word == 'FAILED':
                    await self.api.give_up()
                else:
                    await self.api.give_up(declaration_source='adapter',reason='invalid declaration')
                return
            payload = {'ref':obs.id, 'decision':word, 'direct':answer['vector']}
            call = await self.api.action(payload,steps=steps)
            status = (await self.api.request.status(call.id)).result
            if (call.result['execution_state']!='executed' or call.result['executed_steps']!=steps or
                    status['status']!='completed' or status['executed_steps']!=steps):
                raise ValueError('segment did not execute')
