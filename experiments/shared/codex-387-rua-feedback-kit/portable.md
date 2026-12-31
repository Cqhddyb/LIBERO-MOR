# Feedback under disturbance / 途中扰动下的 RUA 反馈诊断

先与发布者独立公布的 SHA-256 核对 ZIP，再解压到新的空目录。打开 **[index.html](index.html)** 查看三个报告；从解压目录运行以下命令，重新核对所有公开材料（Python 3.10+，仅标准库）。不要在目录内添加文件。它既不调用远程服务，也不会执行模型或仿真。

```sh
python -B -I -S verify.py
```

- **在线控制**：固定小脑已知初始目标；Qwen3-VL-8B-Instruct 在途中选工具，最后报告是否齐平。48 局为同一类任务的 8 次复位、双向请求、三种环境。相机、模型往返、其它控制、模拟钟与回放分列。模型的末帧声明不是裁判；物理在推理时暂停，不是部署节拍。
- **同图双问**：对同一前后图分别询问两个目标。手的方向可能与请求不符。2B 只在两个合法工具之间选择，不是自由编程。移动事实组有额外权限，不能参加普通视觉排行。无语言固定程序在原方向能全对，换指令后却无法同时回答移动双问。
- **路线代价**：只在请求和手的方向一致时查两条真实轨迹。双过不算救回。未选不猜，异向不借轨迹，查表不计在线执行。8B 与 2B 不是同一协议，禁止汇总排名或推断架构原因。

## Independent reproduction

The verifier checks the exact file inventory, then recomputes all three reports from public evidence: physical observations summarized per tick, both measured continuations, organizer receipts and public image-distance matrices. It checks image and packet commitments, **not** the private RGBs, raw generated tokens or new controller runs. The included protocol sources are pinned dependencies, not an execution license. No weights, private task tapes, images, simulator assets, launch tickets or authentication material are supplied. See `THIRD_PARTY_NOTICES.md` for upstream code.

The stopped 8B same-view pilot has no grade. Only its registration and published status are available; the 19 technical receipts are not reconstructed. The free-JSON 2B setup did not pass admission and had no real questions. Neither case is scored as zero.

## Verify another registered same-view participant

Use the **organizer** to supply the independent plan digest, a fresh complete ledger and its original seal. All inputs and the new output directory must be outside this package. These checks validate structure and declared commitments; they do not establish the provenance of a self-issued seal. The host must still enforce isolation, independent registration and non-reuse of trials.

```sh
python -B -I -S verify.py --ledger ../participant.json --plan PLAN_SHA256 --seal LEDGER_SHA256 --out ../participant-report
```

The two output folders `intent/` and `lookup/` each contain a local HTML file, a machine-readable card and 192 question rows. The original 8B online report is not attributed to the new participant. Use `--help` for options. Do not copy the example ledger or relabel its replies as a participant.
