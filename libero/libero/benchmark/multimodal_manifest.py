"""Data-only generator for the LIBERO-MOR / VLA-Diag v2.0 multimodal benchmark.

This module deliberately does not import LIBERO environments, robosuite, or
MuJoCo.  It turns the 40 original LIBERO tasks into deterministic evaluation
specifications; rollout and success checking remain evaluator concerns.

Supports both:
- Legacy v1 manifests (``protocol_version: "mrb-v1"``, ``schema_version:
  "multimodal-robustness-manifest-v1"``, 22 v1 operators, 5 seeds) for strict
  backward compatibility with existing v1 tests.
- Frozen VLA-Diag v2.0 manifests (``protocol_version: "vla-diag-v2"``,
  ``schema_version: "vla-diag-manifest-v2"``, 18 orthogonal core operators,
  4 held-out Layer 3C OOD visual probes, explicit ``s0`` Gate 0.1 identity
  control, 10 seeds, locked 256x256 camera resolution, and suite-matched
  ``TASK_MAX_STEPS``).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


SCHEMA_VERSION = "multimodal-robustness-manifest-v1"
PROTOCOL_VERSION = "mrb-v1"
V2_SCHEMA_VERSION = "vla-diag-manifest-v2"
V2_PROTOCOL_VERSION = "vla-diag-v2"

SUPPORTED_SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
SEVERITIES = ("easy", "medium", "hard")
SEVERITY_LEVEL = {name: index + 1 for index, name in enumerate(SEVERITIES)}
V2_SEVERITIES = ("s0", "easy", "medium", "hard")
V2_SEVERITY_LEVEL = {"s0": 0, "easy": 1, "medium": 2, "hard": 3}

DEFAULT_INIT_STATES_PER_TASK = 50
V2_DEFAULT_CAMERA_HEIGHT = 256
V2_DEFAULT_CAMERA_WIDTH = 256

TASK_MAX_STEPS: dict[str, int] = {
    "libero_spatial": 220,
    "libero_object": 280,
    "libero_goal": 300,
    "libero_10": 520,
}

# These names are the original LIBERO tasks, not the thousands of generated
# LIBERO-Plus variants that also live in bddl_files/ in this repository.
ORIGINAL_TASK_NAMES: dict[str, tuple[str, ...]] = {
    "libero_spatial": (
        "pick_up_the_black_bowl_between_the_plate_and_the_ramekin_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_in_the_top_drawer_of_the_wooden_cabinet_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_next_to_the_cookie_box_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_next_to_the_plate_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_next_to_the_ramekin_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_on_the_cookie_box_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_on_the_ramekin_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_on_the_stove_and_place_it_on_the_plate",
        "pick_up_the_black_bowl_on_the_wooden_cabinet_and_place_it_on_the_plate",
    ),
    "libero_object": (
        "pick_up_the_alphabet_soup_and_place_it_in_the_basket",
        "pick_up_the_bbq_sauce_and_place_it_in_the_basket",
        "pick_up_the_butter_and_place_it_in_the_basket",
        "pick_up_the_chocolate_pudding_and_place_it_in_the_basket",
        "pick_up_the_cream_cheese_and_place_it_in_the_basket",
        "pick_up_the_ketchup_and_place_it_in_the_basket",
        "pick_up_the_milk_and_place_it_in_the_basket",
        "pick_up_the_orange_juice_and_place_it_in_the_basket",
        "pick_up_the_salad_dressing_and_place_it_in_the_basket",
        "pick_up_the_tomato_sauce_and_place_it_in_the_basket",
    ),
    "libero_goal": (
        "open_the_middle_drawer_of_the_cabinet",
        "open_the_top_drawer_and_put_the_bowl_inside",
        "push_the_plate_to_the_front_of_the_stove",
        "put_the_bowl_on_the_plate",
        "put_the_bowl_on_the_stove",
        "put_the_bowl_on_top_of_the_cabinet",
        "put_the_cream_cheese_in_the_bowl",
        "put_the_wine_bottle_on_the_rack",
        "put_the_wine_bottle_on_top_of_the_cabinet",
        "turn_on_the_stove",
    ),
    "libero_10": (
        "KITCHEN_SCENE3_turn_on_the_stove_and_put_the_moka_pot_on_it",
        "KITCHEN_SCENE4_put_the_black_bowl_in_the_bottom_drawer_of_the_cabinet_and_close_it",
        "KITCHEN_SCENE6_put_the_yellow_and_white_mug_in_the_microwave_and_close_it",
        "KITCHEN_SCENE8_put_both_moka_pots_on_the_stove",
        "LIVING_ROOM_SCENE1_put_both_the_alphabet_soup_and_the_cream_cheese_box_in_the_basket",
        "LIVING_ROOM_SCENE2_put_both_the_alphabet_soup_and_the_tomato_sauce_in_the_basket",
        "LIVING_ROOM_SCENE2_put_both_the_cream_cheese_box_and_the_butter_in_the_basket",
        "LIVING_ROOM_SCENE5_put_the_white_mug_on_the_left_plate_and_put_the_yellow_and_white_mug_on_the_right_plate",
        "LIVING_ROOM_SCENE6_put_the_white_mug_on_the_plate_and_put_the_chocolate_pudding_to_the_right_of_the_plate",
        "STUDY_SCENE1_pick_up_the_book_and_place_it_in_the_back_compartment_of_the_caddy",
    ),
}

# Legacy v1 taxonomy (22 operators) preserved unchanged for v1 manifest verification.
MODALITY_PERTURBATIONS: dict[str, tuple[str, ...]] = {
    "vision": (
        "gaussian_noise", "motion_blur", "defocus_blur", "compression",
        "brightness", "shadow", "splash", "occlusion", "camera_shake",
        "camera_pose_shift",
    ),
    "language": (
        "paraphrase", "ambiguous_instruction", "distractor_instruction", "typo",
    ),
    "proprioception": (
        "joint_state_noise", "eef_pose_noise", "missing_proprioception",
    ),
    "action": ("action_execution_noise", "action_delay", "action_dropout"),
    "environment": ("object_dynamics", "distractor_object"),
}
ALL_PERTURBATIONS = tuple(
    perturbation
    for modality in MODALITY_PERTURBATIONS.values()
    for perturbation in modality
)

# Frozen VLA-Diag v2.0 18-Operator Orthogonal Core Taxonomy (5 balanced domains)
V2_CORE_MODALITY_PERTURBATIONS: dict[str, tuple[str, ...]] = {
    "vision": (
        "gaussian_noise",
        "motion_blur",
        "illumination_shift",
        "occlusion",
        "camera_pose_shift",
    ),
    "language": (
        "paraphrase",
        "ambiguous_instruction",
        "distractor_instruction",
        "typo",
    ),
    "proprioception": (
        "proprio_sensor_noise",
        "proprio_dropout_hold",
        "proprio_dropout_zero",
    ),
    "action": (
        "action_execution_noise",
        "action_delay",
        "action_dropout",
    ),
    "environment": (
        "initial_pose_shift",
        "object_dynamics",
        "distractor_object",
    ),
}
V2_CORE_PERTURBATIONS = tuple(
    perturbation
    for modality in V2_CORE_MODALITY_PERTURBATIONS.values()
    for perturbation in modality
)

# 4 Repurposed Visual Operators reserved for Layer 3C Held-Out OOD Transfer
HELD_OUT_OOD_OPS: tuple[str, ...] = (
    "defocus_blur",
    "compression",
    "splash",
    "camera_shake_dynamic",
)

V2_ALL_MODALITY_PERTURBATIONS: dict[str, tuple[str, ...]] = {
    "vision": V2_CORE_MODALITY_PERTURBATIONS["vision"] + HELD_OUT_OOD_OPS,
    "language": V2_CORE_MODALITY_PERTURBATIONS["language"],
    "proprioception": V2_CORE_MODALITY_PERTURBATIONS["proprioception"],
    "action": V2_CORE_MODALITY_PERTURBATIONS["action"],
    "environment": V2_CORE_MODALITY_PERTURBATIONS["environment"],
}
V2_ALL_PERTURBATIONS = tuple(
    perturbation
    for modality in V2_ALL_MODALITY_PERTURBATIONS.values()
    for perturbation in modality
)

# Dual-Track Control Audit: 7 control/interface-sensitive operators evaluated at
# strict unified replan_horizon=8 for chunk-capable models whose native horizon != 8.
TRACK2_CONTROL_OPS: tuple[str, ...] = (
    "action_delay",
    "action_dropout",
    "action_execution_noise",
    "proprio_dropout_hold",
    "proprio_dropout_zero",
    "motion_blur",
    "distractor_instruction",
)

# Operators overlapping RoBustVLA (Guo et al., ICLR 2026) for matched comparison slice.
ROBUSTVLA_MATCHED_OPS: tuple[str, ...] = (
    "gaussian_noise",
    "motion_blur",
    "illumination_shift",
    "occlusion",
    "camera_pose_shift",
    "paraphrase",
    "typo",
    "distractor_instruction",
    "proprio_sensor_noise",
    "action_execution_noise",
    "action_delay",
    "object_dynamics",
    "distractor_object",
)

IMPLEMENTATION_LEVELS = {
    "gaussian_noise": "sensor",
    "motion_blur": "sensor",
    "defocus_blur": "sensor",
    "compression": "sensor",
    "brightness": "scene",
    "shadow": "scene",
    "splash": "sensor",
    "occlusion": "sensor",
    "camera_shake": "scene",
    "camera_pose_shift": "scene",
    "paraphrase": "task",
    "ambiguous_instruction": "task",
    "distractor_instruction": "task",
    "typo": "task",
    "joint_state_noise": "state",
    "eef_pose_noise": "state",
    "missing_proprioception": "sensor",
    "action_execution_noise": "actuator",
    "action_delay": "actuator",
    "action_dropout": "actuator",
    "object_dynamics": "scene",
    "distractor_object": "scene",
}

V2_IMPLEMENTATION_LEVELS = {
    "gaussian_noise": "sensor",
    "motion_blur": "sensor",
    "illumination_shift": "scene",
    "occlusion": "sensor",
    "camera_pose_shift": "scene",
    "defocus_blur": "sensor",
    "compression": "sensor",
    "splash": "sensor",
    "camera_shake_dynamic": "scene",
    "paraphrase": "task",
    "ambiguous_instruction": "task",
    "distractor_instruction": "task",
    "typo": "task",
    "proprio_sensor_noise": "sensor",
    "proprio_dropout_hold": "sensor",
    "proprio_dropout_zero": "sensor",
    "action_execution_noise": "actuator",
    "action_delay": "actuator",
    "action_dropout": "actuator",
    "initial_pose_shift": "state",
    "object_dynamics": "scene",
    "distractor_object": "scene",
}

APPLICATION_SCOPES = {
    "gaussian_noise": "per_frame",
    "motion_blur": "per_frame",
    "defocus_blur": "per_frame",
    "compression": "per_frame",
    "brightness": "episode_static",
    "shadow": "episode_static",
    "splash": "episode_static_mask",
    "occlusion": "episode_static_mask",
    "camera_shake": "episode_static",
    "camera_pose_shift": "episode_static",
    "paraphrase": "episode_static",
    "ambiguous_instruction": "episode_static",
    "distractor_instruction": "episode_static",
    "typo": "episode_static",
    "joint_state_noise": "episode_initialization",
    "eef_pose_noise": "episode_initialization",
    "missing_proprioception": "per_observation",
    "action_execution_noise": "per_control_step",
    "action_delay": "per_control_step",
    "action_dropout": "per_control_step",
    "object_dynamics": "episode_static",
    "distractor_object": "episode_static",
}

V2_APPLICATION_SCOPES = {
    "gaussian_noise": "per_frame",
    "motion_blur": "per_frame",
    "illumination_shift": "episode_static",
    "occlusion": "episode_static_mask",
    "camera_pose_shift": "episode_static",
    "defocus_blur": "per_frame",
    "compression": "per_frame",
    "splash": "episode_static_mask",
    "camera_shake_dynamic": "per_step_ar1",
    "paraphrase": "episode_static",
    "ambiguous_instruction": "episode_static",
    "distractor_instruction": "episode_static",
    "typo": "episode_static",
    "proprio_sensor_noise": "per_observation",
    "proprio_dropout_hold": "per_observation",
    "proprio_dropout_zero": "per_observation",
    "action_execution_noise": "per_control_step",
    "action_delay": "per_control_step",
    "action_dropout": "per_control_step",
    "initial_pose_shift": "episode_initialization",
    "object_dynamics": "episode_static",
    "distractor_object": "episode_static",
}

PERTURBATION_TARGETS = {
    **{name: "all_rgb_cameras" for name in MODALITY_PERTURBATIONS["vision"]},
    **{name: "language_instruction" for name in MODALITY_PERTURBATIONS["language"]},
    "joint_state_noise": "robot_joint_state",
    "eef_pose_noise": "robot_end_effector_state",
    "missing_proprioception": "all_proprioception_fields",
    **{name: "normalized_robot_action" for name in MODALITY_PERTURBATIONS["action"]},
    "object_dynamics": "task_relevant_movable_objects",
    "distractor_object": "physical_workspace",
}

V2_PERTURBATION_TARGETS = {
    **{name: "all_rgb_cameras" for name in V2_ALL_MODALITY_PERTURBATIONS["vision"]},
    **{name: "language_instruction" for name in V2_ALL_MODALITY_PERTURBATIONS["language"]},
    "proprio_sensor_noise": "all_proprioception_fields",
    "proprio_dropout_hold": "all_proprioception_fields",
    "proprio_dropout_zero": "all_proprioception_fields",
    **{name: "normalized_robot_action" for name in V2_ALL_MODALITY_PERTURBATIONS["action"]},
    "initial_pose_shift": "robot_initial_qpos_zero_qvel",
    "object_dynamics": "task_relevant_movable_objects",
    "distractor_object": "physical_workspace",
}

FAILURE_CATEGORIES = {
    "vision": "perception_degradation",
    "language": "instruction_uncertainty",
    "proprioception": "state_estimation_error",
    "action": "control_execution_error",
    "environment": "world_uncertainty",
}

# Legacy v1 severity contract (kept bit-identical for mrb-v1 manifests).
SEVERITY_PARAMETERS: dict[str, dict[str, dict[str, Any]]] = {
    "gaussian_noise": {
        "easy": {"mean_normalized": 0.0, "sigma_normalized": 0.01},
        "medium": {"mean_normalized": 0.0, "sigma_normalized": 0.03},
        "hard": {"mean_normalized": 0.0, "sigma_normalized": 0.05},
    },
    "motion_blur": {
        "easy": {"kernel_size_px": 5, "direction_deg_range": [0.0, 180.0]},
        "medium": {"kernel_size_px": 9, "direction_deg_range": [0.0, 180.0]},
        "hard": {"kernel_size_px": 15, "direction_deg_range": [0.0, 180.0]},
    },
    "defocus_blur": {
        "easy": {"gaussian_sigma_px": 0.5},
        "medium": {"gaussian_sigma_px": 1.7},
        "hard": {"gaussian_sigma_px": 4.0},
    },
    "compression": {
        "easy": {"codec": "jpeg", "quality": 90},
        "medium": {"codec": "jpeg", "quality": 50},
        "hard": {"codec": "jpeg", "quality": 20},
    },
    "brightness": {
        "easy": {"light_intensity_delta": 0.10, "sampling": "seeded_dark_or_bright"},
        "medium": {"light_intensity_delta": 0.40, "sampling": "seeded_dark_or_bright"},
        "hard": {"light_intensity_delta": 0.75, "sampling": "seeded_dark_or_bright"},
    },
    "shadow": {
        "easy": {"light_intensity_factor": 0.90, "ambient_intensity_factor": 0.95, "light_direction_jitter_deg": 3.0},
        "medium": {"light_intensity_factor": 0.64, "ambient_intensity_factor": 0.78, "light_direction_jitter_deg": 12.0},
        "hard": {"light_intensity_factor": 0.34, "ambient_intensity_factor": 0.50, "light_direction_jitter_deg": 30.0},
    },
    "splash": {
        "easy": {"target_coverage_fraction": 0.05, "material_pool": ["water", "milk", "coffee", "juice"]},
        "medium": {"target_coverage_fraction": 0.17, "material_pool": ["water", "milk", "coffee", "juice"]},
        "hard": {"target_coverage_fraction": 0.36, "material_pool": ["water", "milk", "coffee", "juice"]},
    },
    "occlusion": {
        "easy": {"target_coverage_fraction": 0.10, "mask_type": "seeded_polygon"},
        "medium": {"target_coverage_fraction": 0.20, "mask_type": "seeded_polygon"},
        "hard": {"target_coverage_fraction": 0.40, "mask_type": "seeded_polygon"},
    },
    "camera_shake": {
        "easy": {"translation_std_m": 0.002, "rotation_max_deg": 0.7},
        "medium": {"translation_std_m": 0.008, "rotation_max_deg": 2.8},
        "hard": {"translation_std_m": 0.024, "rotation_max_deg": 8.4},
    },
    "camera_pose_shift": {
        "easy": {"translation_max_m": 0.01, "rotation_max_deg": 5.0},
        "medium": {"translation_max_m": 0.03, "rotation_max_deg": 10.0},
        "hard": {"translation_max_m": 0.05, "rotation_max_deg": 15.0},
    },
    "paraphrase": {
        "easy": {"synonym_replacement_probability": 0.20, "semantic_constraint": "preserve_goal"},
        "medium": {"synonym_replacement_probability": 0.50, "semantic_constraint": "preserve_goal"},
        "hard": {"synonym_replacement_probability": 0.85, "semantic_constraint": "preserve_goal"},
    },
    "ambiguous_instruction": {
        "easy": {"attribute_removal_probability": 0.25, "relation_removal_probability": 0.25},
        "medium": {"attribute_removal_probability": 0.60, "relation_removal_probability": 0.60},
        "hard": {"attribute_removal_probability": 0.92, "relation_removal_probability": 0.92},
    },
    "distractor_instruction": {
        "easy": {"num_distractor_clauses": 1, "preserve_original_instruction": True},
        "medium": {"num_distractor_clauses": 2, "preserve_original_instruction": True},
        "hard": {"num_distractor_clauses": 3, "preserve_original_instruction": True},
    },
    "typo": {
        "easy": {"character_corruption_probability": 0.03, "operations": ["delete", "insert", "substitute"]},
        "medium": {"character_corruption_probability": 0.10, "operations": ["delete", "insert", "substitute"]},
        "hard": {"character_corruption_probability": 0.24, "operations": ["delete", "insert", "substitute"]},
    },
    "joint_state_noise": {
        "easy": {"joint_position_std_rad": 0.01},
        "medium": {"joint_position_std_rad": 0.03},
        "hard": {"joint_position_std_rad": 0.05},
    },
    "eef_pose_noise": {
        "easy": {"position_std_m": 0.01, "rotation_std_deg": 5.0},
        "medium": {"position_std_m": 0.03, "rotation_std_deg": 10.0},
        "hard": {"position_std_m": 0.05, "rotation_std_deg": 15.0},
    },
    "missing_proprioception": {
        "easy": {"drop_probability": 0.10, "replacement": "previous_value"},
        "medium": {"drop_probability": 0.50, "replacement": "zero"},
        "hard": {"drop_probability": 1.00, "replacement": "zero"},
    },
    "action_execution_noise": {
        "easy": {"action_std_normalized": 0.01},
        "medium": {"action_std_normalized": 0.05},
        "hard": {"action_std_normalized": 0.10},
    },
    "action_delay": {
        "easy": {"delay_steps": 1},
        "medium": {"delay_steps": 3},
        "hard": {"delay_steps": 5},
    },
    "action_dropout": {
        "easy": {"drop_probability": 0.05, "replacement": "zero_action"},
        "medium": {"drop_probability": 0.10, "replacement": "zero_action"},
        "hard": {"drop_probability": 0.20, "replacement": "zero_action"},
    },
    "object_dynamics": {
        "easy": {"mass_factor_range": [0.80, 1.25], "friction_factor_range": [0.80, 1.25], "sampling": "log_uniform"},
        "medium": {"mass_factor_range": [0.67, 1.50], "friction_factor_range": [0.67, 1.50], "sampling": "log_uniform"},
        "hard": {"mass_factor_range": [0.50, 2.00], "friction_factor_range": [0.50, 2.00], "sampling": "log_uniform"},
    },
    "distractor_object": {
        "easy": {"num_objects": 1, "placement": "seeded_collision_free"},
        "medium": {"num_objects": 3, "placement": "seeded_collision_free"},
        "hard": {"num_objects": 5, "placement": "seeded_collision_free"},
    },
}

# Frozen VLA-Diag v2.0 severity parameter contract (18 Core + 4 Held-Out L3C OOD
# operators, each with explicit Gate 0.1 s0 identity + S1/S2/S3 calibrated levels).
V2_SEVERITY_PARAMETERS: dict[str, dict[str, dict[str, Any]]] = {
    # --- Vision (5 Core) ---
    "gaussian_noise": {
        "s0": {"mean_normalized": 0.0, "sigma_normalized": 0.0},
        "easy": {"mean_normalized": 0.0, "sigma_normalized": 0.01},
        "medium": {"mean_normalized": 0.0, "sigma_normalized": 0.03},
        "hard": {"mean_normalized": 0.0, "sigma_normalized": 0.05},
    },
    "motion_blur": {
        "s0": {"kernel_size_px": 0, "direction_deg_range": [0.0, 180.0], "ref_resolution": 256},
        "easy": {"kernel_size_px": 5, "direction_deg_range": [0.0, 180.0], "ref_resolution": 256},
        "medium": {"kernel_size_px": 9, "direction_deg_range": [0.0, 180.0], "ref_resolution": 256},
        "hard": {"kernel_size_px": 15, "direction_deg_range": [0.0, 180.0], "ref_resolution": 256},
    },
    "illumination_shift": {
        "s0": {
            "light_intensity_delta": 0.0,
            "ambient_intensity_factor": 1.0,
            "light_direction_jitter_deg": 0.0,
            "sampling": "seeded_dark_or_bright",
        },
        "easy": {
            "light_intensity_delta": 0.25,
            "ambient_intensity_factor": 0.85,
            "light_direction_jitter_deg": 5.0,
            "sampling": "seeded_dark_or_bright",
        },
        "medium": {
            "light_intensity_delta": 0.50,
            "ambient_intensity_factor": 0.65,
            "light_direction_jitter_deg": 15.0,
            "sampling": "seeded_dark_or_bright",
        },
        "hard": {
            "light_intensity_delta": 0.80,
            "ambient_intensity_factor": 0.40,
            "light_direction_jitter_deg": 30.0,
            "sampling": "seeded_dark_or_bright",
        },
    },
    "occlusion": {
        "s0": {"target_coverage_fraction": 0.0, "mask_type": "seeded_polygon", "view_mode": "all"},
        "easy": {"target_coverage_fraction": 0.10, "mask_type": "seeded_polygon", "view_mode": "all"},
        "medium": {"target_coverage_fraction": 0.20, "mask_type": "seeded_polygon", "view_mode": "all"},
        "hard": {"target_coverage_fraction": 0.40, "mask_type": "seeded_polygon", "view_mode": "all"},
    },
    "camera_pose_shift": {
        "s0": {"translation_max_m": 0.0, "rotation_max_deg": 0.0},
        "easy": {"translation_max_m": 0.01, "rotation_max_deg": 5.0},
        "medium": {"translation_max_m": 0.03, "rotation_max_deg": 10.0},
        "hard": {"translation_max_m": 0.05, "rotation_max_deg": 15.0},
    },
    # --- Vision (4 Held-Out Layer 3C OOD Visual Probes) ---
    "defocus_blur": {
        "s0": {"gaussian_sigma_px": 0.0},
        "easy": {"gaussian_sigma_px": 0.5},
        "medium": {"gaussian_sigma_px": 1.7},
        "hard": {"gaussian_sigma_px": 4.0},
    },
    "compression": {
        "s0": {"codec": "jpeg", "quality": 100},
        "easy": {"codec": "jpeg", "quality": 90},
        "medium": {"codec": "jpeg", "quality": 50},
        "hard": {"codec": "jpeg", "quality": 20},
    },
    "splash": {
        "s0": {"target_coverage_fraction": 0.0, "material_pool": ["water", "milk", "coffee", "juice"]},
        "easy": {"target_coverage_fraction": 0.05, "material_pool": ["water", "milk", "coffee", "juice"]},
        "medium": {"target_coverage_fraction": 0.17, "material_pool": ["water", "milk", "coffee", "juice"]},
        "hard": {"target_coverage_fraction": 0.36, "material_pool": ["water", "milk", "coffee", "juice"]},
    },
    "camera_shake_dynamic": {
        "s0": {"translation_std_m": 0.0, "rotation_std_deg": 0.0, "ar1_rho": 0.75},
        "easy": {"translation_std_m": 0.002, "rotation_std_deg": 0.5, "ar1_rho": 0.75},
        "medium": {"translation_std_m": 0.005, "rotation_std_deg": 1.5, "ar1_rho": 0.75},
        "hard": {"translation_std_m": 0.010, "rotation_std_deg": 3.0, "ar1_rho": 0.75},
    },
    # --- Language (4 Core) ---
    "paraphrase": {
        "s0": {"synonym_replacement_probability": 0.0, "semantic_constraint": "entity_disjoint_preserve_goal"},
        "easy": {"synonym_replacement_probability": 0.20, "semantic_constraint": "entity_disjoint_preserve_goal"},
        "medium": {"synonym_replacement_probability": 0.50, "semantic_constraint": "entity_disjoint_preserve_goal"},
        "hard": {"synonym_replacement_probability": 0.85, "semantic_constraint": "entity_disjoint_preserve_goal"},
    },
    "ambiguous_instruction": {
        "s0": {"attribute_removal_probability": 0.0, "relation_removal_probability": 0.0},
        "easy": {"attribute_removal_probability": 0.25, "relation_removal_probability": 0.25},
        "medium": {"attribute_removal_probability": 0.60, "relation_removal_probability": 0.60},
        "hard": {"attribute_removal_probability": 0.92, "relation_removal_probability": 0.92},
    },
    "distractor_instruction": {
        "s0": {
            "num_distractor_clauses": 0,
            "preserve_original_instruction": True,
            "punctuation_mode": "clean_normalized",
            "position": "suffix",
            "semantic_mode": "neutral",
        },
        "easy": {
            "num_distractor_clauses": 1,
            "preserve_original_instruction": True,
            "punctuation_mode": "clean_normalized",
            "position": "suffix",
            "semantic_mode": "neutral",
        },
        "medium": {
            "num_distractor_clauses": 2,
            "preserve_original_instruction": True,
            "punctuation_mode": "clean_normalized",
            "position": "suffix",
            "semantic_mode": "neutral",
        },
        "hard": {
            "num_distractor_clauses": 3,
            "preserve_original_instruction": True,
            "punctuation_mode": "clean_normalized",
            "position": "suffix",
            "semantic_mode": "neutral",
        },
    },
    "typo": {
        "s0": {"character_corruption_probability": 0.0, "operations": ["delete", "insert", "substitute"]},
        "easy": {"character_corruption_probability": 0.03, "operations": ["delete", "insert", "substitute"]},
        "medium": {"character_corruption_probability": 0.10, "operations": ["delete", "insert", "substitute"]},
        "hard": {"character_corruption_probability": 0.24, "operations": ["delete", "insert", "substitute"]},
    },
    # --- Proprioception (3 Core — Strictly Observation-Side) ---
    "proprio_sensor_noise": {
        "s0": {
            "joint_std_rad": 0.0,
            "eef_pos_std_m": 0.0,
            "eef_rot_std_rad": 0.0,
            "gripper_std_m": 0.0,
        },
        "easy": {
            "joint_std_rad": 0.01,
            "eef_pos_std_m": 0.005,
            "eef_rot_std_rad": 0.015,
            "gripper_std_m": 0.001,
        },
        "medium": {
            "joint_std_rad": 0.03,
            "eef_pos_std_m": 0.015,
            "eef_rot_std_rad": 0.045,
            "gripper_std_m": 0.003,
        },
        "hard": {
            "joint_std_rad": 0.06,
            "eef_pos_std_m": 0.030,
            "eef_rot_std_rad": 0.090,
            "gripper_std_m": 0.006,
        },
    },
    "proprio_dropout_hold": {
        "s0": {"drop_probability": 0.0, "replacement": "hold", "atomic": True},
        "easy": {"drop_probability": 0.20, "replacement": "hold", "atomic": True},
        "medium": {"drop_probability": 0.50, "replacement": "hold", "atomic": True},
        "hard": {"drop_probability": 1.00, "replacement": "hold", "atomic": True},
    },
    "proprio_dropout_zero": {
        "s0": {"drop_probability": 0.0, "replacement": "zero", "atomic": True},
        "easy": {"drop_probability": 0.20, "replacement": "zero", "atomic": True},
        "medium": {"drop_probability": 0.50, "replacement": "zero", "atomic": True},
        "hard": {"drop_probability": 1.00, "replacement": "zero", "atomic": True},
    },
    # --- Action (3 Core) ---
    "action_execution_noise": {
        "s0": {"action_std_normalized": 0.0},
        "easy": {"action_std_normalized": 0.01},
        "medium": {"action_std_normalized": 0.05},
        "hard": {"action_std_normalized": 0.10},
    },
    "action_delay": {
        "s0": {"delay_steps": 0},
        "easy": {"delay_steps": 1},
        "medium": {"delay_steps": 3},
        "hard": {"delay_steps": 5},
    },
    "action_dropout": {
        "s0": {"drop_probability": 0.0, "replacement": "zero_action"},
        "easy": {"drop_probability": 0.05, "replacement": "zero_action"},
        "medium": {"drop_probability": 0.10, "replacement": "zero_action"},
        "hard": {"drop_probability": 0.20, "replacement": "zero_action"},
    },
    # --- Environment / Physical State (3 Core) ---
    "initial_pose_shift": {
        "s0": {"joint_position_std_rad": 0.0, "zero_qvel": True},
        "easy": {"joint_position_std_rad": 0.03, "zero_qvel": True},
        "medium": {"joint_position_std_rad": 0.10, "zero_qvel": True},
        "hard": {"joint_position_std_rad": 0.20, "zero_qvel": True},
    },
    "object_dynamics": {
        "s0": {"mass_factor_range": [1.0, 1.0], "friction_factor_range": [1.0, 1.0], "sampling": "log_uniform"},
        "easy": {"mass_factor_range": [0.80, 1.25], "friction_factor_range": [0.80, 1.25], "sampling": "log_uniform"},
        "medium": {"mass_factor_range": [0.67, 1.50], "friction_factor_range": [0.67, 1.50], "sampling": "log_uniform"},
        "hard": {"mass_factor_range": [0.50, 2.00], "friction_factor_range": [0.50, 2.00], "sampling": "log_uniform"},
    },
    "distractor_object": {
        "s0": {"num_objects": 0, "placement": "seeded_collision_free_post_init"},
        "easy": {"num_objects": 1, "placement": "seeded_collision_free_post_init"},
        "medium": {"num_objects": 3, "placement": "seeded_collision_free_post_init"},
        "hard": {"num_objects": 5, "placement": "seeded_collision_free_post_init"},
    },
}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def stable_uint32(*parts: object) -> int:
    """Return a process- and platform-independent 32-bit value."""
    payload = _canonical_json([str(part) for part in parts]).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:4], "big", signed=False)


def _is_v2_protocol(protocol_version: str | None) -> bool:
    return str(protocol_version or PROTOCOL_VERSION).strip().lower() == V2_PROTOCOL_VERSION


def modality_for(perturbation: str, *, protocol_version: str | None = None) -> str:
    tables = (
        (V2_ALL_MODALITY_PERTURBATIONS, MODALITY_PERTURBATIONS)
        if _is_v2_protocol(protocol_version)
        else (MODALITY_PERTURBATIONS, V2_ALL_MODALITY_PERTURBATIONS)
    )
    for table in tables:
        for modality, names in table.items():
            if perturbation in names:
                return modality
    raise ValueError(f"unknown perturbation: {perturbation}")


def normalize_suite_name(suite_name: str) -> str:
    name = str(suite_name).strip().lower().replace("-", "_")
    if name not in SUPPORTED_SUITES:
        raise ValueError(
            f"unsupported suite {suite_name!r}; expected one of {', '.join(SUPPORTED_SUITES)}"
        )
    return name


def _read_language(bddl_path: Path) -> str:
    match = re.search(
        r"\(:language\s+([^\n\r\)]*)\)",
        bddl_path.read_text(encoding="utf-8"),
        flags=re.IGNORECASE,
    )
    if match is None:
        raise ValueError(f"missing (:language ...) field in {bddl_path}")
    return match.group(1).strip()


@dataclass(frozen=True)
class TaskMetadata:
    suite: str
    task_id: int
    task_name: str
    language_instruction: str
    bddl_file: str
    init_states_file: str
    num_init_states: int

    @property
    def task_uid(self) -> str:
        return f"{self.suite}:task_{self.task_id:03d}"

    def as_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["task_uid"] = self.task_uid
        return row


class TaskSuiteLoader:
    """Load the 10 original tasks of one official LIBERO suite."""

    def __init__(
        self,
        libero_root: str | Path,
        *,
        num_init_states: int = DEFAULT_INIT_STATES_PER_TASK,
        validate_files: bool = True,
    ) -> None:
        self.libero_root = Path(libero_root).resolve()
        self.num_init_states = int(num_init_states)
        self.validate_files = bool(validate_files)
        if self.num_init_states <= 0:
            raise ValueError("num_init_states must be positive")

    def load(self, suite_name: str) -> list[TaskMetadata]:
        return self.load_filtered(suite_name)

    def load_filtered(
        self,
        suite_name: str,
        *,
        exclude_task_ids: Sequence[int] = (),
    ) -> list[TaskMetadata]:
        """Load only allowed task IDs, skipping excluded files before any read."""
        suite = normalize_suite_name(suite_name)
        excluded = {int(task_id) for task_id in exclude_task_ids}
        if any(task_id < 0 or task_id >= len(ORIGINAL_TASK_NAMES[suite])
               for task_id in excluded):
            raise ValueError(f"exclude_task_ids contains an invalid task for {suite}")
        tasks: list[TaskMetadata] = []
        for task_id, task_name in enumerate(ORIGINAL_TASK_NAMES[suite]):
            if task_id in excluded:
                continue
            bddl_rel = Path(suite) / f"{task_name}.bddl"
            init_rel = Path(suite) / f"{task_name}.pruned_init"
            bddl_path = self.libero_root / "bddl_files" / bddl_rel
            init_path = self.libero_root / "init_files" / init_rel
            if self.validate_files and not bddl_path.is_file():
                raise FileNotFoundError(bddl_path)
            if self.validate_files and not init_path.is_file():
                raise FileNotFoundError(init_path)
            language = _read_language(bddl_path) if bddl_path.is_file() else task_name.replace("_", " ")
            tasks.append(
                TaskMetadata(
                    suite=suite,
                    task_id=task_id,
                    task_name=task_name,
                    language_instruction=language,
                    bddl_file=bddl_rel.as_posix(),
                    init_states_file=init_rel.as_posix(),
                    num_init_states=self.num_init_states,
                )
            )
        return tasks

    def load_many(self, suite_names: Sequence[str]) -> list[TaskMetadata]:
        tasks: list[TaskMetadata] = []
        for suite_name in suite_names:
            tasks.extend(self.load(suite_name))
        return tasks


def load_benchmark_config(path: str | Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - dependency error message
        raise RuntimeError("PyYAML is required to read benchmark_config.yaml") from exc
    config_path = Path(path)
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise ValueError(f"benchmark config must be a mapping: {config_path}")
    return dict(data)


def _unique_strings(values: Any, field: str) -> list[str]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise ValueError(f"{field} must be a list")
    result = [str(value) for value in values]
    if len(result) != len(set(result)):
        raise ValueError(f"{field} contains duplicates")
    return result


def normalize_config(config: Mapping[str, Any]) -> dict[str, Any]:
    benchmark = config.get("benchmark", {})
    sampling = config.get("sampling", {})
    if not isinstance(benchmark, Mapping) or not isinstance(sampling, Mapping):
        raise ValueError("benchmark and sampling must be mappings")

    protocol_version = str(benchmark.get("protocol_version", PROTOCOL_VERSION)).strip().lower()
    if protocol_version not in {PROTOCOL_VERSION, V2_PROTOCOL_VERSION}:
        raise ValueError(f"unsupported protocol_version: {protocol_version!r}")
    is_v2 = _is_v2_protocol(protocol_version)

    suites = [normalize_suite_name(name) for name in _unique_strings(
        benchmark.get("suites", SUPPORTED_SUITES), "benchmark.suites"
    )]
    if len(suites) != len(set(suites)):
        raise ValueError("benchmark.suites contains aliases for the same suite")

    allowed_perturbations = V2_ALL_PERTURBATIONS if is_v2 else ALL_PERTURBATIONS
    raw_perturbations = benchmark.get("perturbations", "core_v2" if is_v2 else "all")
    if is_v2 and isinstance(raw_perturbations, str) and raw_perturbations in {"all", "core_v2"}:
        perturbations = list(V2_CORE_PERTURBATIONS)
    elif is_v2 and isinstance(raw_perturbations, str) and raw_perturbations == "ood_v2":
        perturbations = list(HELD_OUT_OOD_OPS)
    elif is_v2 and isinstance(raw_perturbations, str) and raw_perturbations == "all_v2":
        perturbations = list(V2_ALL_PERTURBATIONS)
    elif not is_v2 and isinstance(raw_perturbations, str) and raw_perturbations == "all":
        perturbations = list(ALL_PERTURBATIONS)
    else:
        perturbations = _unique_strings(raw_perturbations, "benchmark.perturbations")
    unknown = sorted(set(perturbations) - set(allowed_perturbations))
    if unknown:
        raise ValueError(f"unknown perturbations for {protocol_version}: {', '.join(unknown)}")
    if not perturbations:
        raise ValueError("benchmark.perturbations must not be empty")

    allowed_severities = V2_SEVERITIES if is_v2 else SEVERITIES
    severities = _unique_strings(sampling.get("severities", SEVERITIES), "sampling.severities")
    unknown_severities = sorted(set(severities) - set(allowed_severities))
    if unknown_severities:
        raise ValueError(f"unknown severities: {', '.join(unknown_severities)}")
    if not severities:
        raise ValueError("sampling.severities must not be empty")

    seed = int(benchmark.get("seed", 2026))
    num_seeds = int(sampling.get("num_seeds", 10 if is_v2 else 5))
    if num_seeds <= 0:
        raise ValueError("sampling.num_seeds must be positive")
    task_selection = str(sampling.get("task_selection", "first"))
    if task_selection not in {"first", "seeded"}:
        raise ValueError("sampling.task_selection must be 'first' or 'seeded'")

    task_limits = sampling.get("num_tasks_per_suite", "all")
    if not isinstance(task_limits, (str, int, Mapping)):
        raise ValueError("sampling.num_tasks_per_suite must be 'all', an integer, or a mapping")
    init_pool_size = int(sampling.get("init_states_per_task", DEFAULT_INIT_STATES_PER_TASK))
    if init_pool_size <= 0 or init_pool_size > DEFAULT_INIT_STATES_PER_TASK:
        raise ValueError(
            f"sampling.init_states_per_task must be in [1, {DEFAULT_INIT_STATES_PER_TASK}]"
        )

    raw_exclusions = sampling.get("exclude_task_ids", {})
    if not isinstance(raw_exclusions, Mapping):
        raise ValueError("sampling.exclude_task_ids must be a mapping")
    excluded_task_ids: dict[str, list[int]] = {}
    for suite in suites:
        raw_ids = raw_exclusions.get(suite, [])
        if not isinstance(raw_ids, Sequence) or isinstance(raw_ids, (str, bytes)):
            raise ValueError(f"sampling.exclude_task_ids[{suite}] must be a list")
        ids = [int(task_id) for task_id in raw_ids]
        if len(ids) != len(set(ids)):
            raise ValueError(f"sampling.exclude_task_ids[{suite}] contains duplicates")
        if any(task_id < 0 or task_id >= len(ORIGINAL_TASK_NAMES[suite]) for task_id in ids):
            raise ValueError(f"sampling.exclude_task_ids[{suite}] contains an invalid task")
        excluded_task_ids[suite] = sorted(ids)

    normalized: dict[str, Any] = {
        "name": str(benchmark.get("name", "vla_diag_v2" if is_v2 else "libero_multimodal_robustness")),
        "seed": seed,
        "suites": suites,
        "perturbations": perturbations,
        "num_tasks_per_suite": copy.deepcopy(task_limits),
        "task_selection": task_selection,
        "num_seeds": num_seeds,
        "severities": severities,
        "init_states_per_task": init_pool_size,
    }
    if "exclude_task_ids" in sampling:
        normalized["exclude_task_ids"] = excluded_task_ids
    if is_v2:
        normalized["protocol_version"] = V2_PROTOCOL_VERSION
        normalized["camera_height"] = int(benchmark.get("camera_height", V2_DEFAULT_CAMERA_HEIGHT))
        normalized["camera_width"] = int(benchmark.get("camera_width", V2_DEFAULT_CAMERA_WIDTH))
        raw_caps = benchmark.get("task_max_steps", TASK_MAX_STEPS)
        if not isinstance(raw_caps, Mapping):
            raise ValueError("benchmark.task_max_steps must be a mapping")
        normalized["task_max_steps"] = {
            suite: int(raw_caps.get(suite, TASK_MAX_STEPS[suite])) for suite in SUPPORTED_SUITES
        }
    return normalized


def _task_limit(value: Any, suite: str, available: int) -> int:
    selected = value.get(suite, "all") if isinstance(value, Mapping) else value
    if selected == "all":
        return available
    count = int(selected)
    if count <= 0 or count > available:
        raise ValueError(f"num_tasks_per_suite[{suite}] must be in [1, {available}] or 'all'")
    return count


def _select_tasks(
    tasks: Sequence[TaskMetadata],
    count: int,
    selection: str,
    global_seed: int,
    *,
    protocol_version: str = PROTOCOL_VERSION,
) -> list[TaskMetadata]:
    if count == len(tasks) or selection == "first":
        return list(tasks[:count])
    ranked = sorted(
        tasks,
        key=lambda task: (
            stable_uint32(protocol_version, global_seed, "task_selection", task.suite, task.task_name),
            task.task_id,
        ),
    )
    selected_ids = {task.task_id for task in ranked[:count]}
    return [task for task in tasks if task.task_id in selected_ids]


def _paired_init_state_id(
    global_seed: int,
    task: TaskMetadata,
    seed_index: int,
    pool_size: int,
    *,
    protocol_version: str = PROTOCOL_VERSION,
) -> int:
    """Select init states without replacement within each pool-sized cycle."""
    cycle, offset = divmod(int(seed_index), int(pool_size))
    rng_seed = stable_uint32(
        protocol_version, global_seed, task.suite, task.task_id, "init_state", cycle
    )
    rng = np.random.RandomState(rng_seed)
    return int(rng.permutation(pool_size)[offset])


def _variant_seed(
    global_seed: int,
    task: TaskMetadata,
    perturbation: str,
    severity: str,
    seed_index: int,
    *,
    protocol_version: str = PROTOCOL_VERSION,
) -> int:
    return stable_uint32(
        protocol_version,
        global_seed,
        task.suite,
        task.task_id,
        perturbation,
        severity,
        seed_index,
        "variant",
    )


def _variant_id(
    task: TaskMetadata,
    perturbation: str,
    severity: str,
    variant_seed: int,
    *,
    protocol_version: str = PROTOCOL_VERSION,
) -> str:
    token = _canonical_json(
        [protocol_version, task.suite, task.task_id, perturbation, severity, variant_seed]
    ).encode("utf-8")
    prefix = "vd2_" if _is_v2_protocol(protocol_version) else "mrb1_"
    return prefix + hashlib.sha256(token).hexdigest()[:20]


def severity_protocol_digest(*, protocol_version: str = PROTOCOL_VERSION) -> str:
    if _is_v2_protocol(protocol_version):
        payload = {
            "version": V2_PROTOCOL_VERSION,
            "core_modalities": V2_CORE_MODALITY_PERTURBATIONS,
            "held_out_ood_ops": HELD_OUT_OOD_OPS,
            "track2_control_ops": TRACK2_CONTROL_OPS,
            "robustvla_matched_ops": ROBUSTVLA_MATCHED_OPS,
            "implementation_levels": V2_IMPLEMENTATION_LEVELS,
            "application_scopes": V2_APPLICATION_SCOPES,
            "targets": V2_PERTURBATION_TARGETS,
            "parameters": V2_SEVERITY_PARAMETERS,
            "task_max_steps": TASK_MAX_STEPS,
            "default_camera_resolution": [V2_DEFAULT_CAMERA_HEIGHT, V2_DEFAULT_CAMERA_WIDTH],
        }
    else:
        payload = {
            "version": PROTOCOL_VERSION,
            "modalities": MODALITY_PERTURBATIONS,
            "implementation_levels": IMPLEMENTATION_LEVELS,
            "application_scopes": APPLICATION_SCOPES,
            "targets": PERTURBATION_TARGETS,
            "parameters": SEVERITY_PARAMETERS,
        }
    return "sha256:" + hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def build_benchmark_manifest(
    config: Mapping[str, Any],
    libero_root: str | Path,
    *,
    validate_files: bool = True,
) -> dict[str, Any]:
    """Build a deterministic manifest without creating rollouts or task files."""
    normalized = normalize_config(config)
    protocol_version = str(normalized.get("protocol_version", PROTOCOL_VERSION))
    is_v2 = _is_v2_protocol(protocol_version)

    severity_level_map = V2_SEVERITY_LEVEL if is_v2 else SEVERITY_LEVEL
    impl_levels = V2_IMPLEMENTATION_LEVELS if is_v2 else IMPLEMENTATION_LEVELS
    app_scopes = V2_APPLICATION_SCOPES if is_v2 else APPLICATION_SCOPES
    targets = V2_PERTURBATION_TARGETS if is_v2 else PERTURBATION_TARGETS
    param_table = V2_SEVERITY_PARAMETERS if is_v2 else SEVERITY_PARAMETERS

    loader = TaskSuiteLoader(
        libero_root,
        num_init_states=DEFAULT_INIT_STATES_PER_TASK,
        validate_files=validate_files,
    )

    selected_tasks: list[TaskMetadata] = []
    for suite in normalized["suites"]:
        suite_tasks = loader.load_filtered(
            suite, exclude_task_ids=normalized.get("exclude_task_ids", {}).get(suite, [])
        )
        limit = _task_limit(normalized["num_tasks_per_suite"], suite, len(suite_tasks))
        selected_tasks.extend(
            _select_tasks(
                suite_tasks,
                limit,
                normalized["task_selection"],
                normalized["seed"],
                protocol_version=protocol_version,
            )
        )

    entries: list[dict[str, Any]] = []
    for task in selected_tasks:
        for perturbation in normalized["perturbations"]:
            modality = modality_for(perturbation, protocol_version=protocol_version)
            for severity in normalized["severities"]:
                for seed_index in range(normalized["num_seeds"]):
                    variant_seed = _variant_seed(
                        normalized["seed"],
                        task,
                        perturbation,
                        severity,
                        seed_index,
                        protocol_version=protocol_version,
                    )
                    init_state_id = _paired_init_state_id(
                        normalized["seed"],
                        task,
                        seed_index,
                        normalized["init_states_per_task"],
                        protocol_version=protocol_version,
                    )
                    variant_id = _variant_id(
                        task,
                        perturbation,
                        severity,
                        variant_seed,
                        protocol_version=protocol_version,
                    )
                    episode = len(entries)
                    entry: dict[str, Any] = {
                        "episode": episode,
                        "episode_id": variant_id,
                        "variant_id": variant_id,
                        "protocol": (
                            "vla-diag-v2-libero"
                            if is_v2
                            else "libero-original-multimodal-robustness"
                        ),
                        "suite": task.suite,
                        "task_id": task.task_id,
                        "task_uid": task.task_uid,
                        "task_name": task.task_name,
                        "language_instruction": task.language_instruction,
                        "bddl_file": task.bddl_file,
                        "init_states_file": task.init_states_file,
                        "init_state_id": init_state_id,
                        "trial_id": seed_index,
                        "seed_index": seed_index,
                        "seed": variant_seed,
                        # Flat fields keep the specification consumable by
                        # PerturbationSchedule.
                        "kind": perturbation,
                        "severity": severity_level_map[severity],
                        "severity_label": severity,
                        "modality": modality,
                        "implementation_level": impl_levels[perturbation],
                        "perturbation": {
                            "modality": modality,
                            "failure_category": FAILURE_CATEGORIES[modality],
                            "type": perturbation,
                            "severity": severity,
                            "severity_level": severity_level_map[severity],
                            "implementation_level": impl_levels[perturbation],
                            "application_scope": app_scopes[perturbation],
                            "target": targets[perturbation],
                        },
                        "parameters": copy.deepcopy(param_table[perturbation][severity]),
                        "randomness": {
                            "generator": "numpy.random.RandomState",
                            "scope": "variant_local",
                            "seed": variant_seed,
                        },
                    }
                    if is_v2:
                        entry["s0_identity"] = bool(severity == "s0")
                        entry["max_steps"] = int(normalized["task_max_steps"][task.suite])
                        entry["camera_height"] = int(normalized["camera_height"])
                        entry["camera_width"] = int(normalized["camera_width"])
                        entry["track2_control"] = bool(perturbation in TRACK2_CONTROL_OPS)
                        entry["robustvla_matched"] = bool(perturbation in ROBUSTVLA_MATCHED_OPS)
                        entry["held_out_ood"] = bool(perturbation in HELD_OUT_OOD_OPS)
                    entries.append(entry)

    benchmark_meta: dict[str, Any] = {
        "name": normalized["name"],
        "protocol_version": protocol_version,
        "seed": normalized["seed"],
        "artifact_type": "evaluation_specification",
        "contains_rollouts": False,
        "success_checker": "LIBERO env.check_success() (unchanged)",
        "severity_protocol_digest": severity_protocol_digest(protocol_version=protocol_version),
    }
    if is_v2:
        benchmark_meta.update({
            "camera_height": int(normalized["camera_height"]),
            "camera_width": int(normalized["camera_width"]),
            "task_max_steps": copy.deepcopy(normalized["task_max_steps"]),
            "core_operators": list(V2_CORE_PERTURBATIONS),
            "held_out_ood_ops": list(HELD_OUT_OOD_OPS),
            "track2_control_ops": list(TRACK2_CONTROL_OPS),
            "robustvla_matched_ops": list(ROBUSTVLA_MATCHED_OPS),
        })

    manifest: dict[str, Any] = {
        "schema_version": V2_SCHEMA_VERSION if is_v2 else SCHEMA_VERSION,
        "benchmark": benchmark_meta,
        # Compatibility with existing metadata utilities.
        "seed": normalized["seed"],
        "suite": "multi_suite" if len(normalized["suites"]) > 1 else normalized["suites"][0],
        "sampling": copy.deepcopy(normalized),
        "clean_baseline": {
            "included": False,
            "pairing_keys": ["suite", "task_id", "seed_index", "init_state_id"],
            "note": "Use the same task/init-state seed slots for clean baseline rollouts.",
        },
        "tasks": [task.as_dict() for task in selected_tasks],
        "entries": entries,
    }
    manifest["statistics"] = summarize_manifest(manifest)
    validate_manifest(manifest, libero_root=libero_root if validate_files else None)
    return manifest


def manifest_json(manifest: Mapping[str, Any]) -> str:
    """Canonical human-readable serialization used for byte-level checks."""
    return json.dumps(manifest, indent=2, ensure_ascii=True, sort_keys=False) + "\n"


def manifest_sha256(manifest: Mapping[str, Any]) -> str:
    return hashlib.sha256(manifest_json(manifest).encode("utf-8")).hexdigest()


def summarize_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    entries = manifest.get("entries", [])
    if not isinstance(entries, Sequence) or isinstance(entries, (str, bytes)):
        raise ValueError("manifest.entries must be a list")
    task_keys = {(row["suite"], int(row["task_id"])) for row in entries}

    def counts(key_fn: Any) -> dict[str, int]:
        return dict(sorted(Counter(str(key_fn(row)) for row in entries).items()))

    return {
        "total_tasks": len(task_keys),
        "total_variants": len(entries),
        "by_suite": counts(lambda row: row["suite"]),
        "by_modality": counts(lambda row: row["perturbation"]["modality"]),
        "by_perturbation": counts(lambda row: row["perturbation"]["type"]),
        "by_severity": counts(lambda row: row["perturbation"]["severity"]),
        "by_seed_index": counts(lambda row: row["seed_index"]),
    }


def validate_manifest(
    manifest: Mapping[str, Any], *, libero_root: str | Path | None = None
) -> None:
    """Raise ValueError when coverage, IDs, parameters, or pairing drift."""
    schema = manifest.get("schema_version")
    if schema == SCHEMA_VERSION:
        is_v2 = False
        protocol_version = PROTOCOL_VERSION
    elif schema == V2_SCHEMA_VERSION:
        is_v2 = True
        protocol_version = V2_PROTOCOL_VERSION
    else:
        raise ValueError(f"unexpected schema_version: {schema!r}")

    severity_level_map = V2_SEVERITY_LEVEL if is_v2 else SEVERITY_LEVEL
    impl_levels = V2_IMPLEMENTATION_LEVELS if is_v2 else IMPLEMENTATION_LEVELS
    app_scopes = V2_APPLICATION_SCOPES if is_v2 else APPLICATION_SCOPES
    targets = V2_PERTURBATION_TARGETS if is_v2 else PERTURBATION_TARGETS
    param_table = V2_SEVERITY_PARAMETERS if is_v2 else SEVERITY_PARAMETERS

    benchmark = manifest.get("benchmark", {})
    sampling = manifest.get("sampling", {})
    entries = manifest.get("entries", [])
    tasks = manifest.get("tasks", [])
    if not isinstance(entries, list) or not entries:
        raise ValueError("manifest.entries must be a non-empty list")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("manifest.tasks must be a non-empty list")
    if benchmark.get("contains_rollouts") is not False:
        raise ValueError("benchmark specification must not contain rollouts")
    if str(benchmark.get("protocol_version", PROTOCOL_VERSION)) != protocol_version:
        raise ValueError(
            f"protocol_version {benchmark.get('protocol_version')!r} disagrees with schema {schema!r}"
        )

    perturbations = list(sampling.get("perturbations", []))
    severities = list(sampling.get("severities", []))
    num_seeds = int(sampling.get("num_seeds", 0))
    expected_count = len(tasks) * len(perturbations) * len(severities) * num_seeds
    if len(entries) != expected_count:
        raise ValueError(f"expected {expected_count} entries, found {len(entries)}")

    variant_ids: set[str] = set()
    conditions: set[tuple[Any, ...]] = set()
    paired_init_ids: dict[tuple[str, int, int], int] = {}
    task_by_key = {(row["suite"], int(row["task_id"])): row for row in tasks}
    global_seed = int(benchmark.get("seed"))
    root = Path(libero_root).resolve() if libero_root is not None else None

    for index, row in enumerate(entries):
        if int(row.get("episode", -1)) != index:
            raise ValueError(f"entry {index} has non-contiguous episode index")
        perturbation = row.get("perturbation", {})
        kind = str(perturbation.get("type"))
        severity = str(perturbation.get("severity"))
        modality = modality_for(kind, protocol_version=protocol_version)
        seed_index = int(row["seed_index"])
        task_key = (str(row["suite"]), int(row["task_id"]))
        task_row = task_by_key.get(task_key)
        if task_row is None:
            raise ValueError(f"entry {index} references unknown task {task_key}")
        task = TaskMetadata(
            suite=task_row["suite"],
            task_id=int(task_row["task_id"]),
            task_name=task_row["task_name"],
            language_instruction=task_row["language_instruction"],
            bddl_file=task_row["bddl_file"],
            init_states_file=task_row["init_states_file"],
            num_init_states=int(task_row["num_init_states"]),
        )
        expected_seed = _variant_seed(
            global_seed, task, kind, severity, seed_index, protocol_version=protocol_version
        )
        expected_id = _variant_id(
            task, kind, severity, expected_seed, protocol_version=protocol_version
        )
        if int(row["seed"]) != expected_seed or row.get("variant_id") != expected_id:
            raise ValueError(f"entry {index} has a non-reproducible seed or variant_id")
        if row.get("episode_id") != expected_id:
            raise ValueError(f"entry {index} episode_id must equal variant_id")
        if row.get("kind") != kind or row.get("severity_label") != severity:
            raise ValueError(f"entry {index} flat perturbation fields disagree")
        if int(row.get("severity", -1)) != severity_level_map[severity]:
            raise ValueError(f"entry {index} has wrong numeric severity")
        if perturbation.get("modality") != modality or row.get("modality") != modality:
            raise ValueError(f"entry {index} has wrong modality")
        if row.get("implementation_level") != impl_levels[kind]:
            raise ValueError(f"entry {index} has wrong implementation level")
        if perturbation.get("application_scope") != app_scopes[kind]:
            raise ValueError(f"entry {index} has wrong application scope")
        if perturbation.get("target") != targets[kind]:
            raise ValueError(f"entry {index} has wrong perturbation target")
        if row.get("parameters") != param_table[kind][severity]:
            raise ValueError(f"entry {index} has parameters outside the fixed severity protocol")
        if row.get("randomness", {}).get("seed") != expected_seed:
            raise ValueError(f"entry {index} randomness seed disagrees with variant seed")
        if is_v2:
            if bool(row.get("s0_identity")) != (severity == "s0"):
                raise ValueError(f"entry {index} s0_identity flag disagrees with severity {severity!r}")
            expected_cap = int(benchmark.get("task_max_steps", TASK_MAX_STEPS)[task.suite])
            if int(row.get("max_steps", -1)) != expected_cap:
                raise ValueError(f"entry {index} max_steps disagrees with suite cap {expected_cap}")
            if (
                int(row.get("camera_height", -1)) != int(benchmark.get("camera_height", -2))
                or int(row.get("camera_width", -1)) != int(benchmark.get("camera_width", -2))
            ):
                raise ValueError(f"entry {index} camera resolution disagrees with benchmark header")

        variant_id = str(row["variant_id"])
        if variant_id in variant_ids:
            raise ValueError(f"duplicate variant_id: {variant_id}")
        variant_ids.add(variant_id)
        condition = task_key + (kind, severity, seed_index)
        if condition in conditions:
            raise ValueError(f"duplicate condition: {condition}")
        conditions.add(condition)

        pair_key = task_key + (seed_index,)
        init_state_id = int(row["init_state_id"])
        if not 0 <= init_state_id < int(sampling["init_states_per_task"]):
            raise ValueError(f"entry {index} init_state_id is outside the configured pool")
        previous = paired_init_ids.setdefault(pair_key, init_state_id)
        if previous != init_state_id:
            raise ValueError(f"task/seed slot {pair_key} is not paired across conditions")

        if root is not None:
            if not (root / "bddl_files" / row["bddl_file"]).is_file():
                raise ValueError(f"entry {index} has missing BDDL file: {row['bddl_file']}")
            if not (root / "init_files" / row["init_states_file"]).is_file():
                raise ValueError(f"entry {index} has missing init-state file: {row['init_states_file']}")

    expected_conditions = {
        (task["suite"], int(task["task_id"]), kind, severity, seed_index)
        for task in tasks
        for kind in perturbations
        for severity in severities
        for seed_index in range(num_seeds)
    }
    if conditions != expected_conditions:
        raise ValueError("manifest does not cover the configured Cartesian product")
    if manifest.get("statistics") != summarize_manifest(manifest):
        raise ValueError("manifest.statistics does not match entries")
    if benchmark.get("severity_protocol_digest") != severity_protocol_digest(
        protocol_version=protocol_version
    ):
        raise ValueError("severity protocol digest mismatch")


def write_manifest(manifest: Mapping[str, Any], output_path: str | Path) -> Path:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(manifest_json(manifest), encoding="utf-8")
    return target


def generate_manifest(
    config_path: str | Path,
    libero_root: str | Path,
    output_path: str | Path,
    *,
    validate_files: bool = True,
) -> dict[str, Any]:
    config = load_benchmark_config(config_path)
    manifest = build_benchmark_manifest(config, libero_root, validate_files=validate_files)
    write_manifest(manifest, output_path)
    return manifest
