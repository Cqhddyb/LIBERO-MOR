# Bring a visual supervisor / 接入自己的视觉上层

**被测接口只有两次返回。** 用户给出“只推物体 X 直到和 Y 齐平”的指令。小脑已知目标，先伸手。在外界可能移动物体后，上层比较两张图，调用一次路线工具；执行后再看最后一帧，只判断两件物体此时是否等深。主办者判定任务结果。不要向上层暴露当前分支、时钟键、原始轨迹、真值、特权小脑或模拟器。

[题目与完整分支](../codex-378-rua-midreach-relocation/README.md) · [线协议](../codex-379-rua-midreach-visual-tools/wire379.py) · [可信会话](../../../scripts/vla_diag_rua_midreach_host.py) · [物理驱动](../../../scripts/vla_diag_rua_midreach_live.py) · [独立读者](../../../scripts/vla_diag_rua_midreach_report.py) · [预登记](../2027-01-01-codex-380-rua-midreach-card.md)

## 先看一个实测示例

[打开离线报告](report/report.html) · [逐题结果 CSV](report/requests.csv) · [机器可读的卡片](report/card.json) · [两阶段原始回执和方法](../codex-379-rua-midreach-visual-tools/README.md)

Qwen3-VL-8B-Instruct 在 48 次在线执行中严格通过 36 次，和始终保持原路线完全相同。12 次只能靠改道救回的请求全部未改道，12 次终局未对齐均误报为已对齐。不要据此推断模型内部原因。8 个复位不是 48 个独立任务，整组净增区间 `[0, 0]` 只是因为这批每个复位都和对照选得一样。仿真停表，不用控制墙钟减模拟时间估算等待；实际两次往返之和为 382.085 秒。

从仓库根目录执行以下命令独立核对 **全部三份** 示例文件，不发题、不读摄像头、不运行模型：

```sh
python -B -I -S scripts/vla_diag_rua_midreach_report.py --example --verify experiments/shared/codex-380-rua-midreach-card/report
```

Expected canonical card: `e70e69b993e02c4dc596c155a0c3ea044ab173ecdccf32c724d25b0747283fa3`. Replace `--verify ...` with `--out new-folder` to regenerate. These are the organizer's recorded trials, not a third-party certification.

## 1. Try the interface without a robot

From the repository root, Python 3.10+ standard library, no accelerator, checkpoint, network or simulation. The tests inject synthetic frames, commands, outcomes and wait times. They **do not** certify an external installation or launch a participant.

```sh
python -B -I -S -m unittest discover -s experiments/shared/codex-380-rua-midreach-card -v
```

## 2. Only send these bytes to the participant

Copy **only** `wire379.py` into an otherwise isolated worker. The organizer owns the source checkout, task bank, answer keys, clocks, camera handles, permissions and private receipts. No worker-side simulator import or file access to the organizer's registry. There is no model or code sandbox in the SDK. Launch only vetted isolated services and enforce resource, data and exit policies separately.

The same stateless handler receives two **freshly constructed** packets per episode. A packet starts with one ASCII JSON line `{frames: [SHA-256 ...], prompt: text}` followed by exactly two or three consecutive 256 × 256 × 3 HWC RGB8 buffers. Use the unmodified prompts in `wire379`. The second packet includes the first two cached frames and one new capture; do not recapture old observations, re-query an expired turn or share chat history across calls. Replies must be plain data, never executable code.

```python
from wire379 import receive, enc, sha

def answer(stream, generate):
    raw, prompt, frames = receive(stream)
    # A trusted instrumented adapter records actual token IDs, plain decoded
    # text and generation time. Greedy, single response, <= 24 new tokens.
    input_ids, output_ids, text, ns = generate(prompt, frames)
    return dict(packet=sha(raw), prompt=sha(prompt.encode()), images=list(map(sha, frames)),
                input_tokens=sha(enc(input_ids)), length=len(input_ids), generated=output_ids,
                text=text, ns=ns)
```

- At 16 completed ticks: images from 12 and 16. Output `{"tool":"keep"}` or `{"tool":"redirect"}`. Redirect shifts the path outward by 90 mm; it does not ask a hidden oracle to select a lane. No movement, target moved and reference moved are matched at the same reset. A syntactically invalid tool call is **not** an infrastructure exception: the host continues straight, records the actual consequence, and awards the upper zero task credit.
- After 280 ticks: images from 12, 16 and 280, and the actually executed tool in the fixed prompt. Return `{"aligned":true}` or `{"aligned":false}`. This report has no influence on physics. Invalid claims are missing, not `false`. The last-frame question is not a claim of 20-tick release or uninterrupted safety. A measurement or transport failure is different from either invalid answer: stop, preserve the spent key and do not retry.

## 3. Register and run on the organizer side

Freeze a private specification of model snapshot, preprocessing and prompt handling, generation and token instrumentation, libraries, transport, resource profile and code revision. Keep its SHA-256 independently. The CLI prints canonical JSON to stdout and its digest to stderr. A digest is an integrity commitment, **not** permission to run a job.

```sh
python -B -I -S scripts/vla_diag_rua_midreach_report.py --register "$POLICY_SHA256" > plan.json
```

Use binary redirection or UTF-8 without BOM. Independently publish the plan digest before issuing the first trial. The 48 tickets are specific to this participant and must not be reused. A registry on one machine is not a distributed scheduler: the organizer must check global consumption and capacity. A new directory is not permission to repeat a ticket.

The [organizer driver](../../../scripts/vla_diag_rua_midreach_live.py) supplies the two fixed controllers, checks their shared prefix, writes the selected continuous actions and independently replays without graphics. It requires the original qualified Windows CPU physics profile (Python 3.10.22, original LIBERO/robosuite/MuJoCo dependencies, native GLFW views and exact state/command matching). Run an organizer script from the repository root with `-B -I` **without** `-S`. A different physics or rendering stack may require separate qualification. No remote node, scheduler, model downloader or shell execution is configured. The organizer supplies two trusted functions:

```python
from pathlib import Path
import sys
sys.path.insert(0, str(Path('scripts').resolve()))
import vla_diag_rua_midreach_live as evaluator
from vla_diag_rua_midreach_host import read

# admit(policy_sha, ticket_sha) checks permission, health and non-reuse.
# transport(packet, seconds) enforces the hard timeout, sends ONLY the
# unmodified packet to the isolated worker and returns answer(...) as a dict.
if __name__ == '__main__':
    seal = evaluator.run(read(Path('plan.json')), PLAN_SHA256,
                         PRIVATE_REGISTRY, admit, transport)
    print(seal)
```

The placeholders above are organizer inputs. No job is issued by importing the modules. Use a durable private registry outside the checkout and one writer. `STOP` at the registry root or inside `midreach-<PLAN_SHA256>` halts progress. Approve once, **never** restart a partially attempted panel. Retain the complete question and response receipts, bytes written to the native interface, action clock and replay evidence locally. Keep the final digest separately from the untrusted transport. Alternative trusted harnesses can use `Session.begin`, `observe`, `finish` directly; see [synthetic fixtures](test380.py). A successful byte match cannot attest to camera origin or isolation on an untrusted machine.

## 4. Independent recount

```sh
python -B -I -S scripts/vla_diag_rua_midreach_report.py --ledger "$PRIVATE_REGISTRY/midreach-$PLAN_SHA256/ledger.json" --plan "$PLAN_SHA256" --seal "$SEAL" --out my-card
```

Use `--verify my-card` in place of `--out my-card` to compare all three files. The reader requires the complete roster. Only `ledger.json` is intended for evaluator review after privacy checks; never upload the raw registry. Zero eligible rescues or harms renders as a dash, not as a perfect or zero rate. Net paired intervals sample complete resets (all six cells), not 48 independent tasks. Do not interpret a raw completion, policy-independent tool success, or a positive self-report as evidence of feedback use.
