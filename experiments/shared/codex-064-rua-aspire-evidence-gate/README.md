# Codex 064 - RoboRSIBench ASPIRE evidence gate

This is the missing evaluator-side layer between the public ASPIRE runner and VLA-Diag's independent physical checker.

The ASPIRE documentation gives us four artifacts that are valuable for a RUA benchmark:

1. the plan -> run -> inspect lifecycle and the direct/transfer split;
2. a frozen behavior/frozen-manifest.sha256 for Exam provenance;
3. model-usage.json with separate by_source.gateway and by_source.policy accounting; and
4. explicit SAM3/Contact-GraspNet ports and health snapshots.

Codex 064 turns those artifacts into a deterministic evidence receipt. It checks that the run is tied to the pinned ASPIRE policy tree, that Exam does not reset or write skills, that Transfer declares a source dependency, that external model attempts are not double-counted, and that the two perception services are healthy on distinct ports.

It deliberately does not import the official RoboRSIBench score or treat done() as success. A ready_for_independent_checker receipt still requires:

    independent VLA-Diag Check
     -> strict / strict20 / relaxed / weak
     -> contact + terminal-hold audit
     -> CPU/no-render replay
     -> Codex 058 Diagnostic Card bridge

The ASPIRE track remains separate from the frozen native LIBERO model table. Only the canonical full-process card fields may be compared across tracks.

## Input contract

The CLI consumes the artifacts produced by a real ASPIRE run:

    python experiments/shared/codex-064-rua-aspire-evidence-gate/aspire_evidence_gate.py [arguments]

Required arguments are policy-root, preflight-receipt, plan, model-usage, ports, service-health, run-receipt, protocol, phase, scene, target, seed, and out. Pass manifest for Exam and omit it for Playground.

The run-receipt.json is a small host-side normalized receipt containing declaration, events, and skill_provenance.downstream_reads; it is not an official success import.

## Evidence boundary

- Playground is development/skill construction and can never enter the score denominator.
- Exam is score-eligible only after the independent VLA-Diag checker and replay pass; it cannot reset or write skills.
- api.model.open and api.model.coding belong to by_source.gateway.
- api.model.request and attempt records belong to by_source.policy and each (request_id, attempt) must be unique.
- api.done, ASPIRE report.json, and an official success flag are preserved as declarations/evidence only.
- The receipt keeps physical_trials = 0 and model_scores = 0 until the downstream checker/card pipeline admits the episode.

## Tests

    python -m unittest discover -s experiments/shared/codex-064-rua-aspire-evidence-gate -p test_*.py -v

This commit contains contract tests and no physical RUA trial.
