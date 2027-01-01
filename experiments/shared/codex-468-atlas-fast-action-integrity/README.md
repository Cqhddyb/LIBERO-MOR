# π0-fast：连续动作不是解码成功的凭据

[实验记录](../2027-01-02-codex-468-atlas-fast-action-integrity.md) · [原始版本和对象代次](sources.json) · [CPU 校准](codec468.py) · [逐块结果](calibration.json) · [在线观察器](../../../scripts/vla_diag_fast_integrity.py)

**仅看执行器收到的七维向量，不能分辨策略原本给出了零块，还是解码器发生回退。** 这里的零块是在归一化空间中。固定同一本体状态，合法的零块、没有动作头、空载荷和只有一个系数，在这组校准里得到逐字节相同的最终动作。换三个本体状态，结论均相同；三个状态之间的最终动作却不同。

| 人工输出 | 每次实际取得的系数数 | 识别结果（各 3 块） | 非零指令拍 | 至少一个通道被裁剪的拍 |
|---|---:|---|---:|---:|
| 合法零块 | 70 | 解码成功 | 30/30 | 10/30 |
| 合法小量 | 70 | 解码成功 | 30/30 | 10/30 |
| 合法大量 | 70 | 解码成功 | 30/30 | 30/30 |
| 缺动作头 | 未调用 | 动作头缺失 | 30/30 | 10/30 |
| 空载荷 | 0 | 系数数量错误 | 30/30 | 10/30 |
| 过短载荷 | 1 | 系数数量错误 | 30/30 | 10/30 |

**为什么会动？** 在 002 历史 z-score 口径下，解码零先还原成动作均值，再在前六个通道加回本体状态，最后转 float32 并裁剪到 `[-1,1]`。夹爪没有状态回加，但其均值也不为零。这里的“非零”仅指命令数值，不是机器人运动。正常小量和大量输入分别是全 0.25、全 5 的人工归一化数组，经过真实 FAST 编码再解码。本体取发布统计的均值、均值加 0.5 或 4 个标准差，用于覆盖裁剪边界，不保证物理可达。

这是**固定版本的 18 个 CPU 接口对照**，不是 18 个模型回答。两侧共用人工词元和本体；一次不观察，一次在原解码过程中观察。归一化数组（包括 dtype）、反归一化后的 float32、最后裁剪后的命令逐字节一致。九个刻意构造的回退块都在十拍中给出非零夹爪。没有调用模型、仿真或回放；不能估计旧测评中的回退率，也不能据此推断旧模型的失败原因。`decoded` 只表示走完这版解码路径，不证明语义正确或无量化误差。

## 复算

只查已发表结果和观察器反例：`python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/test_integrity468.py`（NumPy）。

重新运行对照：使用 [清单](sources.json) 指定提交的 OpenPI 源码目录和独立的本地资产目录。将 `physical-intelligence/fast` 中列出的五个文件、`gs://big_vision/paligemma_tokenizer.model` 和公开检查点的 `assets/physical-intelligence/libero/norm_stats.json` 放入资产目录，最后一项以 `assets_physical-intelligence_libero_norm_stats.json` 命名。不需要大权重。仅在隔离且受信的 Python 环境运行：脚本校验固定散列后执行编解码器文件、从原版源文件选出的解码和数值变换方法，不导入完整 JAX 模型。实测 CPython 3.10.22、NumPy 1.24.3、SciPy 1.13.1、sentencepiece 0.2.1、transformers 4.53.2、tokenizers 0.21.4。这里不是原 GPU 环境复现。不要使用 `-O`，上游用断言检查系数形状。

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/codec468.py \
  --openpi /absolute/openpi --assets /absolute/extracted --verify
```

## 接入测评方

在独占的单线程受信策略进程中，用 `ObservedDecoder(original)` 只包住 `ExtractFASTActions` 的输出 tokenizer。一次实际推理后调用 `sent, event = observer.finish(result['actions'])`。不得为了审计重问模型或重新推理。记录提案来源、是否被选用、`event` 和实际执行器收据，独立核对 `sent_sha256`。`native_sha256` 是裁剪前的本机 float32 命令，`normalized_sha256` 仅为转换成小端 float32 后的摘要。若实际部署没有解码分支观测，只能填未知。回退块仍占预算，不能改成静止、排除任务或更改独立裁判。观察器丢弃上游异常打印的词元；其计时开销须留在服务时间里。

本版本为十拍 FAST，不可截成八拍给另一条 RUA 轨道顶替。若用于代理，委托、实际换写者、提案解码和应用动作是四件事。不能把回退归因为上层主动控制，也不能因此自动扣掉物理成功。
