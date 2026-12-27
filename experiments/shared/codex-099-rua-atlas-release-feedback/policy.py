"""Read-only routing probe using the local ASPIRE-shaped API, not the official policy."""
KEYS = ('view/front/rgb', 'view/wrist/rgb', 'view/description')


class BasePolicy:
    def __init__(self, api):
        self.api = api


class Policy(BasePolicy):
    async def handshake(self):
        if self.api.phase != 'exam' or self.api.remaining_steps != 0:
            raise ValueError('read-only development worker')
        return KEYS

    async def interact(self):
        obs = await self.api.read(KEYS, capture_ref=True, encoded=True)
        items = obs.result['items']
        views = [obs.attachments[items[k]['index']] for k in KEYS[:2]]
        result = await self.api.model.call(images=views, meta=items[KEYS[2]]['value'])
        # A classification is not a claim of completion. No action or physical label.
        await self.api.give_up(declaration_source='adapter', reason=result.result['choice'])
