"""Second policy on the frozen low-workspace panel, with exactly the 190 simulator and replay."""
import plan191 as panel
from plan191 import base, need
import run190 as runner
from resume110 import exclusive, policy_profile


def profile(client, gpu):
    gate = base.gate
    gate.handshake(client.info,gate.NATIVE.entry.read_bytes(),gate.NATIVE)
    client.smoke_check()
    need(exclusive(client,gpu), 'device busy during warmup')
    response = policy_profile(client)
    need(exclusive(client,gpu), 'device shared during probes')
    return response


if __name__ == '__main__':
    args = runner.arguments()
    need(args.run, 'the common runner starts its own CPU child')
    runner.run(args,panel.locked(),base.gate.NATIVE.entry,profile,panel.HERE/'plan.json')
