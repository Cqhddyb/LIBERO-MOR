"""Local restricted Atlas policy: actions apply to the next segment, never arbitrary code."""
KEYS = ('view/front/rgb','view/wrist/rgb','view/description')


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
            views = [obs.attachments[items[k]['index']] for k in KEYS[:2]]
            meta = items[KEYS[2]]['value']
            if meta['stage'] != stage:
                raise ValueError('observation out of order')
            reply = await self.api.model.call(images=views, meta=meta)
            word = reply.result['choice']
            if not steps:
                if word == 'DONE':
                    await self.api.done()
                elif word == 'FAILED':
                    await self.api.give_up()
                else:
                    await self.api.give_up(declaration_source='adapter',reason='invalid declaration')
                return
            result = await self.api.action({'skill':word,'ref':obs.id},steps=steps)
            status = (await self.api.request.status(result.id)).result
            if (result.result['execution_state']!='executed' or result.result['executed_steps']!=steps or
                    status['status']!='completed' or status['executed_steps']!=steps):
                raise ValueError('segment did not execute')
