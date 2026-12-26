# Codex 055 · portable v2 manifest hashes

While preparing Codex 054, the current Windows checkout exposed a real
cross-platform admission bug: `evaluate_vla.py` hashed the raw file bytes, while
the v2 manifest gate used canonical JSON.  The same manifest therefore received
different SHA-256 values under CRLF and LF checkouts, and a subset prepared on
one host could be rejected on another host before any rollout.

This patch makes the v2 run hash use
`libero.libero.benchmark.multimodal_manifest.manifest_sha256(manifest)`, which
is independent of line endings.  Legacy manifests keep their historical raw
byte hash so existing receipts are not reinterpreted.

Changed entrypoints:

- `scripts/evaluate_vla.py`
- `scripts/execute_benchmark.py`

The fix is infrastructure-only.  It starts no simulator, loads no policy and
adds zero physical trials or model scores.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-055-v2-manifest-hash-portability `
  -p "test_*.py" -v

python scripts/evaluate_vla.py `
  --manifest experiments/shared/vla-diag-v2-robustness/manifest_v2_core.json `
  --subset-spec experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json `
  --policy mock --condition paired --max-episodes 5 --dry-run
```

The dry run must report the canonical v2 hash:

```text
ce107f07ee20755d3e05bf27b9b7dcbd066fa3dc6339e11c3067f5fc79f86173
```
