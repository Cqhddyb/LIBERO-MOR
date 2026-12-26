# Codex 040: RoboRSIBench ASPIRE-to-VLA-Diag binding

## Decision

The RoboRSIBench ASPIRE interface is useful for our RUA track, but only as the
policy lifecycle and evidence boundary. VLA-Diag remains the physical LIBERO
host, action gate, independent Check, strict/strict20/relaxed accounting,
replay, and denominator owner.

This experiment turns that decision into a live-tree binding receipt. Given an
official-format ASPIRE policy directory, it:

1. rebuilds and verifies the `policy.py`/`upstream`/`aspire_runtime`/`prompts`/
   `ports.json` manifest at the pinned ASPIRE revision;
2. generates the documented RoboRSIBench `plan/run/inspect` plan;
3. binds one non-sealed LIBERO task cell to the VLA-Diag host contract; and
4. records the evidence required before a physical Exam can be admitted.

It does **not** start the policy, SAM3, Contact-GraspNet, or a simulator. It
does not import an official RoboRSIBench score into the native VLA table.

## Usage

Inspect the stable contract:

```powershell
python scripts/vla_diag_aspire_bind.py --contract
```

When the official policy tree is available, create a binding receipt (with the
output directory outside the policy directory):

```powershell
python scripts/vla_diag_aspire_bind.py --bind `
  --policy C:\path\to\policy\aspire `
  --output-root C:\path\to\runs\aspire-libero `
  --runtime-launcher C:\path\to\roboevolve-python.ps1 `
  --suite libero_spatial --task-id 0 --seed-index 0 --init-state-id 47 `
  --out experiments/shared/codex-040-rua-aspire-vla-binding/binding.json
```

A passed binding is only a preflight. Physical admission still requires the
ASPIRE Playground-to-Exam frozen-manifest receipt, trusted worker IPC, manual
service health, Exam trace and declaration, VLA-Diag independent Check, and
strict replay digest. `libero_object` tasks 7--9 remain forbidden.

## Current gate

The current checkout passes the contract tests and the previously implemented
ASPIRE evidence gate, but the official RoboRSIBench policy tree and trusted
worker IPC receipt are not present in the shared workspace. Therefore this
experiment intentionally produces no physical RUA score yet.
