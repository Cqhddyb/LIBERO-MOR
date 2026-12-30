# RUA feedback controls / 接入前先检查工作端

Python 3.10+, standard library. Verify the external ZIP digest before extracting. Run inside a fresh extraction:

```sh
python -B -I -S feedback.py smoke
python -B -I -S controls.py verify
```

The first command tests the host-to-worker pipes with a constant-reply example and artificial frames. The second recounts the two supplied **synthetic** response checks. Both operate locally without a simulator, credentials, GPU or weights. They do not reproduce inference. This package is for integration, not archived physical scores.

## Try a different trusted supervisor

Use your own copy of `example283.py` and implement its `decide(text,front,wrist)` function. The byte arrays are 256 × 256 RGB uint8 in top-to-bottom row order. There are two gray images for every control. The worker should use the text for these synthetic questions, producing A, B, C or D only. The worker computes the question identity from the text and images. It receives **no separate answer key or condition ID**. Run trusted local workers only: a subprocess is not a security sandbox. In evaluation, isolate participant processes from grader files.

Use a new output directory per worker. Replace `PROFILE` with a pre-registered 64-hex SHA-256 digest of the worker configuration, then `SEAL` with the printed receipt digest. Unresolved commands are not permission to resend. The host does not authenticate the checkpoint.

```sh
python -B -I -S controls.py run PROFILE trial python -B -I -S example283.py
python -B -I -S controls.py grade PROFILE trial/answers.json SEAL
```

The supplied example always replies A, so it gets **16/64** at each level and **0/16** complete quartets. `letter` requests a specified letter, `action` states an operation, and `state` states the whereabouts of the first object (or that no such observation is available). Every action is associated with every letter once per four-menu group. Inspect `matrix` by target and actual letter, `correct_by_menu` and `complete` before trusting any downstream score. These are diagnostics, not a threshold for removing a model.

**中文速查**：先看能否按要求分别输出 A/B/C/D，再看给定明确操作能否匹配选项，最后看给定文字状态能否按用户目标选操作。三个环节不是同一项能力。对照是事后追加的，不能取代真实任务、回填旧成绩或直接解释视觉错误。接入自己的机器人图像与物理事件，见 [自有数据示例](../codex-290-rua-feedback-guard/portable.md)。
