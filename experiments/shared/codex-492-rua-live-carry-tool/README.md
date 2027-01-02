# Did the supervisor actually correct the motion?

**Protocol and tests, not a score.** The intervention starts three ticks later than in [476](../codex-476-rua-carry-compensation/README.md). The [registration](../2027-01-02-codex-492-rua-live-carry-tool.md) records admission separately. Prior counterfactuals cannot substitute for this run.

1. A fixed geometric skill takes one of four routes at each of four starts. Its original horizontal command is suppressed for either two or nine ticks beginning at zero-based action 132. There are 16 requests, 32 decision points and two distinct physical continuations per point. Each original scene has exactly one live decision. This is not end-to-end skill discovery.
2. The supervisor sees the instruction and three cached images: front after 125 actions, front and wrist after 146. The live condition also gets the horizontal distance between two **public hand observations**, in millimeters. The question is about **object** progress along the requested direction. Hand distance is neither object truth nor an oracle for whether a correction will succeed. Neither the disturbance label nor the simulator handle is available to the model.
3. The live Boolean answer selects continue or the fixed eight-tick planar patch. No other policy can override this bit. The worker must resume in that scene before its wall budget expires. The same image bytes and question without the hand reading are used in a separate no-history **shadow** request only after the original scene has finished. The alternative physical continuation and the independent no-render replays are evaluator work, never extra policy trials.
4. Count rescues and harms against the same request without correction. Compare the live selector to the shadow, always continue, always patch, and hand distance below 65 mm. Both interruption levels of one request use the same question polarity. Polarity is balanced across requests but is **not** a within-request comparison. The shadow's matched-branch result is not its own online run.
5. In lockstep the upper wait is charged to wall time, not to simulated time. Also check whether any write permission would remain at 20 Hz: after 350 ms exactly one slot remains; after any longer positive wait none remains. A partial patch is not an observed trajectory here. Report no real-time success rate. Camera, model round trip and hand-back intervals can overlap; do not add their totals to episode wall time.

From the repository root (standard library; no equipment, weights, private data or live calls):

```sh
python -B -I -S -m unittest discover -s experiments/shared/codex-492-rua-live-carry-tool
```

[Tool and byte intervention](../../../scripts/vla_diag_rua_live_carry.py) · [content registry](plan492.py) · [trusted organizer](physical492.py) · [paired scoring](score492.py) · [alternate set recount](audit492.py). The tests use invented replies and sensor inputs. They do not establish that any model passed a physical task.
