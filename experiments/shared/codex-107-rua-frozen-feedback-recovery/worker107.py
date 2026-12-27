"""RUA worker for the final 40 ticks only; no access to the simulator or checker."""
import hashlib

KEYS = ('view/front/rgb','view/wrist/rgb','view/description')


class BasePolicy:
    def __init__(self, api):
        self.api = api


class Policy(BasePolicy):
    async def handshake(self):
        if self.api.phase != 'exam' or self.api.remaining_steps != 40:
            raise ValueError('unexpected exam budget')
        return KEYS

    async def interact(self):
        pin = None
        for stage in (2,3):
            obs = await self.api.read(KEYS, encoded=True, capture_ref=True)
            items = obs.result['items']
            cameras = [obs.attachments[items[k]['index']] for k in KEYS[:2]]
            desc = items[KEYS[2]]['value']
            note = desc['note']
            if (desc['meta']['stage']!=stage or hashlib.sha256(note['text'].encode()).hexdigest()!=note['digest']
                    or pin is not None and note['digest']!=pin):
                raise ValueError('frozen memory or stage changed')
            pin = note['digest']
            result = await self.api.model.call(images=cameras, meta=desc['meta'], note=note)
            word = result.result['choice']
            if stage == 2:
                act = await self.api.action({'skill':word, 'ref':obs.id},steps=40)
                status = (await self.api.request.status(act.id)).result
                if (act.result['execution_state']!='executed' or act.result['executed_steps']!=40 or
                        status['status']!='completed' or status['executed_steps']!=40):
                    raise ValueError('physical continuation did not execute')
            elif word=='DONE':
                await self.api.done()
            elif word=='FAILED':
                await self.api.give_up()
            else:
                await self.api.give_up(declaration_source='adapter',reason='invalid declaration')
