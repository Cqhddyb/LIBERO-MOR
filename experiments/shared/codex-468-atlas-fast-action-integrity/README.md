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

## 共同面板接线核查（不构成模型准入）

[策略适配器](../../../scripts/vla_diag_pi0_fast_chunk.py)只接收原始双 RGB、末端位置、xyzw 四元数、两指读数与指令，不能传场景号、答案或成功信号。和旧 002 一样，两图翻双轴后由上游处理调整大小；3+4+2 转成 3+3+2，128 个随机单位四元数和两个极点逐位一致。每次重置将 JAX 随机键设为 60500。每条 560 拍，每 10 拍一次提案，没有策略端第二个动作队列。对照的是相同观测下的**传输**，不是不同传感器或写者的真实动作表现。

| 核查 | 结果 | 不说明什么 |
|---|---|---|
| [410 条任务文字 × 4 种人工归一化状态](prompts.json) | 1,640 次编码，36–57 / 180 词元，每组都保留 180 个不同指令，零截断 | 不等于语言理解、执行或状态辨识；仅查这四种状态 |
| [标准子进程与人工模型](transport.json) | 两流各 56 个块、560 拍，命令与包摘要均相同；各含一次人工缺头回退 | 不等于真实模型、RUA 运行或接入后的故障率 |

运行 `python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/transport468.py` 复核标准子进程；用 `python -B -I -m unittest discover -s experiments/shared/codex-468-atlas-fast-action-integrity -p 'test*468.py'` 运行无模型测试。使用上一节的隔离依赖及离线环境，加上[236 已发布的 pilot 与 full](../codex-236-atlas-native-start-kit/README.md)可复核文字：

```sh
python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/prompts468.py \
  --openpi /absolute/openpi --assets /absolute/extracted --pilot /absolute/pilot --full /absolute/full
```

真实部署必须由受信评测方提供受限工作进程、独立预占和永久消费记录。`VLA_FAST_AUDIT` 指向仓库外新文件，动作尝试先落盘，输出摘要在返回前写入；审计开销在真实阻塞内，日志缺失、输入变更或推理失败不能按未发重试。该文件不是集群锁，也不认证模型。仅校准/合成验证通过时，不能授权真实推理、发题或填补结果。

### 检查词表版本差异

在上述环境分别使用 `sentencepiece==0.2.0` 和 `0.2.1`，将 `prompts468.py` 换成 [parity468.py](parity468.py)，省略 `--pilot`。对每个版本，按相同次序将每个 180 位的词元、有效位、因果位和损失位一并纳入承诺。1,640 份的完整结果均为 `02d08b47d8aa2f7beb503e48f9415d3b0a7ee76829f12fd5d68fe5f02979b054`。部署候选只核三个独立人工文本，和两个本地版本的 `sentinel` 一致；这不能担保任意指令、动作 BPE 或推理环境一致。

## 检查点承诺与离线候选身份

[14 件完整 SHA-256](checkpoint.json) 对应 [同一组固定发布代次](sources.json)，共 10,849,709,967 字节；每件分别通过发布长度、MD5、CRC32C 和独立 SHA-256 重读。适配器在实载前仍重核本地完整集合。CPU 候选的实际解释器 3.10.6 在已核离线环境中复算 18 组人工解码结果与本机一致；这不涉及模型加载或机器人任务。

```sh
# 仅核 236 已发布清单中的请求元数据；无需权重或仿真
python -B -I -S experiments/shared/codex-468-atlas-fast-action-integrity/entry468.py \
  /absolute/pilot /absolute/full
```

[预览](entry.json)规范摘要 `be630abc9d8e3c3cd87b5ba658233a8b5e16fb051a913b0b1369baca2be66e12`。12 个先导在 410 内，不另加。六个历史模型空间共有 2,460 个候选身份，**不是 2,460 个已完成样本**。私有评测方可加 `--claims /absolute/blocked.json`，传单一 JSON 数组，含既有、已发、失败和未知键（SHA-256 小写十六进制）。本机另核既有 OFT 的 148 个占位，检查新请求、重置、物理重置与回放键在登记库中不冲突。公开脚本不含私有历史，不能验证外部存储是否完整。计数和预览不能替代服务预占、逐次输入核准、模型门禁、实时资源准入或物理执行。`authorized=false`、`gate_passed=false`、`score=null`。

## 完整 OpenPI 变换核查（无模型）

[程序](preflight468.py)用[固定介质及包版本](preflight_files.json)导入 OpenPI，按历史适配器的 **z-score + extra delta** 组合输入输出。不是切换到默认分位数，也不是加载模型。仅需[源清单](sources.json)中的 OpenPI、PaliGemma 词表、FAST 五个文件和一份归一化参数；不需要任务集、检查点参数或 GPU。审查固定源和依赖、核对清单后，在可信隔离离线环境、仓库根目录执行：

```sh
# norm-only-root 只放 assets/physical-intelligence/libero/norm_stats.json
CUDA_VISIBLE_DEVICES='' JAX_PLATFORMS=cpu JAX_ENABLE_X64=0 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/preflight468.py \
  --source /absolute/openpi --norm-only-root /absolute/norm \
  --pal /absolute/paligemma_tokenizer.model --codec /absolute/codec
```

[结果](preflight.json)：5 份人工输入均有 47 个有效前缀词元。前视、腕视只改变相应图像；换文本只改变词元前缀；移动本体 X 同时改变连续状态和前缀。占位的第三路全零、对应掩码为真，这是该配置的约定。对六组人工输出，未加观察的变换与带观察的变换在各自一次解码后相同；再用 JSON 中的均值与标准差、float32 状态往返及只对前六通道的回加逐位复核。三种回退都得到十拍非零夹爪，和有效全零归一化输出一样；大幅值控制十拍均发生裁剪。这里不含策略采样，不估计任一事件在真实模型上的发生率。

## 预先固定的合成输入门禁

`python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/gate468.py` 只在本地重算[候选身份](gate_plan.json)，并不加载权重。该命令需要 NumPy 和 Pillow。若有评测端提供的完整独立收据，加 `--read receipt.json` 可重算接口判据。仍需另核原收据承诺、设备和服务身份。不要把自行生成的 JSON 当作实测。

首次和复位后各给同一段两步人工输入，角色不进模型，比较策略归一化、七轴命令、裁剪和夹爪；随后四次独立复位，各改变一个输入。第二步同时换语言和 X，第一步锚定 06 基准。没有额外热身。6 个重置和 8 个提案各自有预定次序和身份；一旦调用不得补发。按真实解码分支报告异常，不从最终动作是否非零猜测。所有比较通过也只说明这组人工输入可区分，不说明策略真的理解、执行或完成了任务。`authorized` 不会被本工具设为真。

## 原生整局接线：解码、交付和实写 / FAST native transport

[受信侧客户端](native468.py)按 `vla_diag_atlas_session.episode` 的 `queue/reset/predict` 协议工作。构造时须先独立核角色、准入、环境和完整名册。提供全局 slot、固定请求、真实重置证据、握手原字节、当前工作器内的零起局号、历史禁发集合、受信的 `exchange_once(keys, blob)`。它**不能**自己启动服务，也不授予试验许可。

1. `exchange_once` 必须在发送前将全部键与输入持久排他记录。一次重置一个键；每次预测同时认原始 float32 输入和旋转、姿态变换后的入口输入两个键。任一出现过都拒发。不能用换主机、换局号或改变 JSON 精度获取第二次机会。两种身份都不等于神经网络最终词元身份。内存集合只用于提前拒绝。
2. 执行器独立记录 560×7 小端 float32。由独立监督器封存并核对实际工作器整份私有日志（首行 `interface` 和所有局的连续边界），给本局 `finish(applied, segment, expected)` 的 `segment` 是从该次 reset 行到最后一次 receipt 行的原始 113 行，保留 LF；`expected` 是该段独立 SHA-256。切片本身不认证来源，也不能排除其他地方有额外调用。
3. `finish` 给出 56 块实际返回与实写的次序、完整字节和事件统计。`fallback_ticks` 是解码没有正常完成的**命令拍**，`nonzero_grip_on_fallback` 是其中夹爪命令非零的拍数，不是实际夹持或任务成败。计时和可达性仍需完整评测宿主，动作合格不代替回放或任务裁判。

```sh
python -B -I experiments/shared/codex-468-atlas-fast-action-integrity/test_native468.py
```

In-memory tests only. A fixture delivers 55 decoded chunks and one missing-header fallback. All ten fallback gripper commands are nonzero. The client keeps the full 560-tick denominator and rejects either zeroing those commands or changing a negative zero in the last tick. This is not a measurement of a deployed checkpoint.
