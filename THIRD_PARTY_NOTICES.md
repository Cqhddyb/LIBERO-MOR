# Third-party notices

LIBERO-MOR builds on the simulator, task definitions, initial states and utilities
from the following projects:

- LIBERO: https://github.com/Lifelong-Robot-Learning/LIBERO
- LIBERO-Plus: https://github.com/sylvestf/LIBERO-plus
  (source checkout base commit `4976dc3`).

The inherited `libero/libero/envs`, utility and registry code, BDDL tasks and
initial-state files retain their upstream authorship and applicable terms.
This public snapshot separates the MOR evaluation framework and its 40 tasks
from the expanded LIBERO-Plus task bank. See `docs/release_provenance.md`.

Simulator mesh/texture assets are downloaded separately from the upstream
asset distribution, and retain their respective source terms. Model adapters
integrate external projects; their code, weights and backbones are installed
separately under the respective project licenses. No external model weights or
vendored model source trees are included here.

The source checkout did not contain a standalone LIBERO-Plus LICENSE file.
No new blanket license or ownership claim over upstream material is assigned
by this release. Consult the linked upstream repositories and distributions
for the applicable terms.
