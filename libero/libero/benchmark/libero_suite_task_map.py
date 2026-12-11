"""The 40 original tasks evaluated by LIBERO-MOR, in frozen manifest order."""

from .multimodal_manifest import ORIGINAL_TASK_NAMES

libero_task_map = {suite: list(names) for suite, names in ORIGINAL_TASK_NAMES.items()}
# Keep the upstream registry API importable; LIBERO-90 is outside this protocol.
libero_task_map["libero_90"] = []
