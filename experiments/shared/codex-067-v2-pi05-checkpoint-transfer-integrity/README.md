# Codex 067 · full checkpoint transfer integrity

Codex 057 originally checked only the three OpenPI marker files.  During a
cross-server transfer that is insufficient: the markers can exist while a
multi-gigabyte OCDBT shard is still incomplete.  Codex 067 creates a complete
source manifest and fails closed unless a target has exactly the same relative
files, byte sizes and SHA-256 hashes.

This is a provenance gate only.  It creates no rollout and no score, and it does
not change the frozen Codex 061/063 denominators.

## Usage

Create a manifest on the trusted source:

```bash
python experiments/shared/codex-067-v2-pi05-checkpoint-transfer-integrity/checkpoint_transfer_integrity.py \
  --checkpoint /path/to/pi05_libero \
  --write-manifest artifacts/rua/codex-067/pi05_source_manifest.json
```

Verify the copied target before launching a real-weight experiment:

```bash
python experiments/shared/codex-067-v2-pi05-checkpoint-transfer-integrity/checkpoint_transfer_integrity.py \
  --checkpoint /path/to/pi05_libero \
  --expected-manifest artifacts/rua/codex-067/pi05_source_manifest.json \
  --out artifacts/rua/codex-067/pi05_target_integrity.json
```

The existing three marker checks remain necessary, but this gate additionally
rejects missing, extra or byte-changed files.

## Tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-067-v2-pi05-checkpoint-transfer-integrity `
  -p "test_*.py" -v
```
