# Codex 049 · RoboRSIBench ASPIRE policy preflight

This package is the **static provenance gate** before a real ASPIRE
Worker↔VLA-Diag IPC run.  It uses the RoboRSIBench ASPIRE contract documented
at the official page:

<https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/>

The preflight deliberately does **not** import or execute `policy.py`, start
SAM3 or Contact-GraspNet, create a physical trajectory, or compute a score.
It checks:

- `policy.py` exists, parses, and declares `class Policy(BasePolicy)`;
- the ASPIRE `upstream/` checkout is exactly pinned to the admitted commit;
- `aspire_runtime/`, `prompts/`, and `ports.json` are present;
- SAM3 and Contact-GraspNet ports are valid and distinct;
- adapter-owned policy/config files have a deterministic manifest and receipt
  hash;
- the zero-score boundary and sealed-holdout flag remain fail-closed.

Run the tests from the repository root:

```powershell
python -m unittest discover -s experiments/shared/codex-049-rua-aspire-policy-preflight -p "test_*.py" -v
```

Run a real preflight once a RoboRSIBench policy directory is available:

```powershell
python experiments/shared/codex-049-rua-aspire-policy-preflight/aspire_policy_preflight.py `
  --policy-root C:\path\to\RoboRSIBench\policy\aspire `
  --output artifacts/rua/codex-049/aspire_preflight.json
```

A `passed` receipt is still not a physical RUA result.  The next gates are
real Worker IPC, manual service-health receipts, VLA-Diag independent checking,
strict/strict20/relaxed/weak scoring, and CPU/no-render replay.  RoboRSIBench's
own score is never imported into the native VLA leaderboard.
