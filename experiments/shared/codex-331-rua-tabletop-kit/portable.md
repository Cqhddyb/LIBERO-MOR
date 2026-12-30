# Four-table RUA audit | offline

Verify the ZIP SHA-256 against the separately published `archive.json` **before** extraction or execution. Extract into its own empty folder. Keep inputs, outputs and notes outside. Use Python 3.10+ with its standard library, no network, weights, GPU, package installation or simulator:

```sh
python -B -I -S verify.py
```

The command checks the registered inputs and rebuilds independent reports. A nonzero exit rejects the audit. The source list detects drift; it does not authenticate itself or this program. Use the trusted external ZIP digest. To check one part at a time:

- `python -B -I -S verify.py exercise` simulates the question/answer exchange, without physics or a model.
- `python -B -I -S verify.py controls` checks the camera, ordered physical receipts, motion channel, host stop test and fixed decision controls. The pilot and remainder are distinct. No learned participant is scored here.
- `python -B -I -S verify.py pilots` checks two real CPU supervisors, the independent worker records, decisions and the paired picture. Open `experiments/shared/codex-330-rua-tabletop-paired-peers/paired.svg` after verification. `paired.json` has all the counts.

These are **fixed-skill development pilots** on one object pair, four resets and 16 positions per supervisor, not 16 independent tasks or a test of unrestricted code agents. Stops remain in the denominator. A correct first command can follow two wrong answers. A different preceding command can change the next image. For per-call comparisons, use only identical requests and token inputs. Report full-session gains and losses over all starts. Worker service sits inside the host wait, not on top of it. The simulated clock advances for issued blocks; these times do not measure real-time deployment.

## Your own sealed pilot

Use a trusted, complete 322 ledger, a plan hash saved **before** the trial and a final ledger hash from the recorder. These are canonical object hashes, not hashes of the compressed bytes. This example saves the public 328 report outside the kit:

```sh
python -B -I -S verify.py participant --plan PLAN_SHA256 --seal LEDGER_SHA256 --ledger ../trial/ledger.json.gz --json > ../report.json
python -B -I -S verify.py participant --plan PLAN_SHA256 --seal LEDGER_SHA256 --ledger ../trial/ledger.json.gz --verify ../report.json
```

The dedicated device enrollment additionally requires `--worker` and `--worker-seal` together. Generic enrollments verify the registered host protocol, not worker identity or pure compute. The two included CPU participants have extra joined records checked by `pilots`. Do not run participant programs in this kit or send any of its answers to a model. Limit inputs to your trusted local records. None of these commands repeat physical simulation, inference or authentication of a remote machine.

This is a subset of LIBERO-MOR. `sources.json` identifies the upstream revision and hashes of protocol, receipt and reference files. Some modules are present because their source bytes are part of a frozen protocol; use only the entry points above. See `THIRD_PARTY_NOTICES.md`. This kit grants no additional rights over third-party material.
