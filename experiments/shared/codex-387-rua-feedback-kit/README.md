# Feedback audit kit · 途中反馈与改道代价

[实验登记](../2027-01-01-codex-387-rua-feedback-kit.md) · [包内用法](portable.md) · [91 项输入清单](sources.json) · [ZIP 摘要](archive.json) · [构建器](bundle387.py)

**先分清三个问题。** 机器人是否真的完成了任务？换一条指令，代理会不会跟着换目标？选择不同工具能救回哪些失败，又会把多少原本的成功改坏？它们不是同一个成功率。

| 复核内容 | 本次结果 | 能说明什么 |
|---|---|---|
| [在线控制与末态自报](../codex-380-rua-midreach-card/report/report.html) | 8B 严格 36/48；救回 0/12；误报齐平 12 次 | 终点成功掩盖了没有纠错；声明不能代替物理裁判 |
| [无语言对照](../codex-381-rua-visual-exposure/README.md) → [同图问题](../codex-382-rua-same-view-intent/README.md) | 原方向后图 48/48；移动双问 0/32 | 手的方向和场景信息可以构成捷径 |
| [同图换指令](../codex-385-rua-schema-constrained/report/report.html) | 受限 2B 普通 1/32 对，额外移动事实 0/32 对 | 目标移动时常改道，不等于能区分是谁移动 |
| [两路代价](../codex-386-rua-route-consequences/report/report.html) | 同向 48 格，救回 12、改坏 25，相对全保持净少 13 | 查表揭示误改代价，不是新增物理成绩 |

## 不安装依赖，如何独立复核？

已拿到 ZIP：先核对 SHA-256 `7cd0f4e32e7708d7dbf42377d870c09ff5554b15935598b63ef451c95d32c041`，解压到新空目录。在解压目录运行 `python -B -I -S verify.py`，然后打开 `index.html`。入口逐项核对来源、准入与版本，重算三张卡并对照 HTML、JSON 和 CSV。入口仅在独立包内使用，第三方的输入与输出留在包外。[参加者复核方式](portable.md)。

有仓库：在根目录执行。首条使用新文件名，不覆写已有包。第二条比较**整个 ZIP 的字节**，不解压用户传入的文件。每次都从允许清单建立新的临时目录并复算，手机或电脑可直接阅读已解压的静态报告。

```sh
D=experiments/shared/codex-387-rua-feedback-kit
python -B -I -S "$D/bundle387.py" rua-feedback-audit-387.zip
python -B -I -S "$D/bundle387.py" --verify rua-feedback-audit-387.zip
python -B -I -S -m unittest discover -s "$D"
```

The deterministic ZIP contains 95 members (7,597,557 bytes): 91 public files from `827e4f54`, plus the verifier, source manifest, index and usage notes. Text line endings are normalized before packing. Stored ZIP entries avoid cross-version compression differences. The entry point verifies the payload before importing experiment readers. **Verify the outer digest first**: no program can attest to its own integrity. Inherited sources are pinned for protocol checks, with `THIRD_PARTY_NOTICES.md`; do not launch embedded experimental sources. The ZIP is a public evidence bundle, not a claim of double-blind anonymity.

[383](../2027-01-01-codex-383-rua-intent-worker.md) 的先导被中止。这里只验登记并引用 19 份技术进度记录，不复原私有回答；[384](../codex-384-rua-paired-2b/admission-failure.json) 未通过准入。两项均无成绩。对第三方账本，复核器要求与 385 完全相同的逐问输入包摘要、独立登记与封口，拒绝复用示例身份或原始计时回执。它不能判断自签承诺是否真实；原始图像、逐词元答复和实际运行隔离仍需主办方保管与核查。既不从哈希复原图像，也不重新推理、回放仿真或申领任何实验许可。
