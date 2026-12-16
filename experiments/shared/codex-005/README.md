# Phase 4 · 隐藏标签的已知故障试验

[计划与分母](../2026-12-16-codex-005-blind.md) · [冻结判定规则](predict.py) · [完整结果](summary.json)

## 复核封存结果

在仓库根目录用 Python 3.10+ 执行 `python experiments/shared/codex-005/score.py`，不需要仿真依赖。脚本检查承诺摘要、逐项重建原始证据、比较封存预测和重新预测，最后生成 `summary.json`。可用 `git show 61ed7b1:experiments/shared/codex-005/commitment.json` 查阅解封前的文件摘要。`predict.py` 在 `5a7e0b6` 已锁定。预测进程只读取匿名 JSON。作者知道故障设计，预测过程没有独立第三方盲评。

## 数据和编码

每个案例的四格顺序固定为 `original_A, original_B, swapped_A, swapped_B`。`first` 为首次稳定双指接触对象，`-` 表示没有抓取。`lift`、`carry` 对应送给控制器的对象，`success` 按评测请求判断。选择对照从已完成的同布局实测轨迹重标，要求非指令对象从未入篮。对未抓案例，`rescue` 依次列出仅恢复夹爪、仅恢复下降、两者都恢复时的四格成功向量。

四个诊断任务各用初态 0，正常、固定 A、固定原 A 槽和沿用原位置复用 [004](../codex-004/rollouts.csv) 的 16 条正常轨迹。新仿真 64 条。控制器、初态和其他参数一致，单独修复一种故障对应二因素表中保留另一故障的那一行。所有恢复比较合计仍只涉及 80 条不同的底层轨迹。数据没有独立的修复试验样本。

## 重跑

在独立检出内使用 [004 环境](../codex-004/README.md)，按该页设置环境变量和资产、复核 Linux 交接哈希。重跑命令会更新匿名记录和原始表，请保留已发布文件以便比较。随机 ID 每轮不同。

```sh
set -e
d=experiments/shared/codex-005
out=$(mktemp -d)
mkdir "$out/raw"
for i in 0 1 2 3; do
  for kind in open height both loss_after_lift; do
    python "$d/inject.py" "$i" "$kind" "$out/raw"
  done
done
python "$d/mask.py" "$out/raw" "$out/sealed"
python -I "$d/predict.py" "$d/evidence.json" "$d/predictions.json"
# 先封存 evidence.json、predictions.json、commitment.json，再读取标签
cp "$out/sealed/key.json" "$out/sealed/injected.csv" "$d/"
python "$d/score.py"
```
