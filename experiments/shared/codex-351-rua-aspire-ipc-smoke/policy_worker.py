"""Minimal external worker used only by the score-free IPC smoke."""
from __future__ import annotations

import hashlib
import json
import sys

PROTOCOL = "vla-diag-rua-aspire-ipc-smoke-v1"


class BasePolicy:
    pass


class Policy(BasePolicy):
    """ASPIRE-shaped worker; it never receives evaluator state or a scorer."""

    def action(self, request):
        tick = request["tick"]
        value = 0.1 if tick % 2 == 0 else -0.1
        return [value, 0.0, -value]


def digest(action):
    raw = json.dumps(action, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def main():
    policy = Policy()
    actions = 0
    for raw in sys.stdin:
        request = json.loads(raw)
        kind = request.get("type")
        if kind == "start":
            print(json.dumps({
                "type": "hello", "protocol": PROTOCOL,
                "base_class": "Policy(BasePolicy)", "entrypoint": "policy.py",
                "policy_revision": "smoke-worker-v1", "continuous_action": True,
                "score_claims": False,
            }, separators=(",", ":")), flush=True)
        elif kind == "observe":
            action = policy.action(request)
            actions += 1
            print(json.dumps({
                "type": "act", "protocol": PROTOCOL,
                "request_id": request["request_id"], "action": action,
                "mode": "hybrid", "action_digest": digest(action),
                "declaration": "worker_completed_action",
            }, separators=(",", ":")), flush=True)
        elif kind == "finish":
            print(json.dumps({
                "type": "finished", "protocol": PROTOCOL, "status": "clean",
                "score_claims": False, "actions": actions,
            }, separators=(",", ":")), flush=True)
        else:
            raise RuntimeError("unknown host request")


if __name__ == "__main__":
    main()
