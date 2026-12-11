# Core-code release provenance

This snapshot was extracted from the LIBERO-MOR research workspace built on
LIBERO-Plus commit `4976dc3`, retaining the current working versions of MOR
source files. The new repository preserves its own initial GitHub commit.
It does not copy the research workspace's Git history, private run notes,
logs, caches, model weights or raw evaluation results.

The manifest SHA256 is
`2b1caa800b6fd9fd6420fad15b0eef1a000919dd365327b8313ac53ba4ef2d89`.
The manifest, 40 BDDL task definitions, 40 saved initial-state files,
`multimodal_manifest.py`, `multimodal_perturbations.py`, execution engine and
paired metric implementation are copied unchanged from the workspace.

Release-only portability changes:

- Limit the task registry to the 40 original manifest tasks (same task order);
  derive registry counts rather than requiring 10,030 expanded task files.
  Defer simulator imports so policy planning stays independent of MuJoCo.
- Replace server-specific source/environment/checkpoint paths with explicit
  kwargs, environment variables or `third_party/` defaults. Use `cuda:0` as
  the portable default in UniVLA/CogACT backends.
- Provide configurable isolated-worker factories for AVA-VLA, TBD-VLA and Octo.
  Locate the TBD policy package from the installed upstream package.
- Put Matplotlib cache files under project-local `.cache`.
- Add packaging, installation documentation, project-local asset/path setup
  and CI. No perturbation parameters or success predicates are retuned.

`release_checksums.json` records hashes of the public payload and identifies
files copied byte for byte versus files adjusted for this public snapshot.
Scene assets and external model frameworks are intentionally not vendored.
