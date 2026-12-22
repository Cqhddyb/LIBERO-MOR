"""Frozen 20-task x 4-suite specification for VLA-Diag Core Suite v1 (P0-1, P0-2).

Strictly preserves sealed holdout tasks 7-9 in libero_object (orange_juice,
salad_dressing, tomato_sauce) with zero reads, zero prompts, and zero rollouts.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from typing import Any, Sequence


SCHEMA_VERSION = "vla-diag-core-v1"
CONTROL_HZ = 20
SETTLE_STEPS = 10
INIT_INDICES: tuple[int, ...] = (0, 1, 2, 3, 4)

SUITE_MAX_STEPS: dict[str, int] = {
    "libero_spatial": 220,
    "libero_object": 280,
    "libero_goal": 300,
    "libero_10": 520,
}

SUITES_ORDER: tuple[str, ...] = (
    "libero_spatial",
    "libero_object",
    "libero_goal",
    "libero_10",
)

SEALED_OBJECT_TASK_INDICES: frozenset[int] = frozenset({7, 8, 9})
SEALED_OBJECT_TASK_NAMES: frozenset[str] = frozenset({
    "pick_up_the_orange_juice_and_place_it_in_the_basket",
    "pick_up_the_salad_dressing_and_place_it_in_the_basket",
    "pick_up_the_tomato_sauce_and_place_it_in_the_basket",
})
SEALED_PROMPT_STRINGS: tuple[str, ...] = (
    "orange juice",
    "orange_juice",
    "salad dressing",
    "salad_dressing",
    "tomato sauce",
    "tomato_sauce",
)

PROBE_FAMILIES: dict[str, dict[str, str]] = {
    "s0": {"dimension": "Clean", "description": "Zero-strength paired identity control (s=0)"},
    "C1_spatial": {"dimension": "C1", "description": "Object XY swap or relation-preserving landmark-cluster shift (>=10 cm)"},
    "C1C2_swapped_B": {"dimension": "C1_C2_quartet", "description": "Swapped layout + partner target B completing 2x2 behavioral signature quartet"},
    "C2_rebind": {"dimension": "C2", "description": "Same-qpos counterfactual language rebinding tracking G_new and G_old shortcut"},
    "C3a_displacement": {"dimension": "C3", "description": "Online 8 cm collision-free horizontal target shift upon 12 cm approach"},
    "C3b_grasp_slip": {"dimension": "C3", "description": "15-step forced gripper open after 2-step >=35 mm lifted grasp"},
    "C4a_exo_target_occl": {"dimension": "C4", "description": "Exocentric agentview target bounding-box occlusion (wrist clean)"},
    "C4a_exo_bg_ctrl": {"dimension": "C4_ctrl", "description": "Matched-area non-target exocentric background occlusion control"},
    "C4b_wrist_blackout": {"dimension": "C4", "description": "Wrist camera blackout (agentview clean; NC for single-view models)"},
    "C4c_proprio_offset": {"dimension": "C4", "description": "Observation-only +6 cm EEF position bias (NC for verified zero-proprio models)"},
    "C5a_transient_occl": {"dimension": "C5", "description": "15-step clean preview + 25-step active-view target occlusion + full recovery"},
    "C5b_subgoal_interrupt": {"dimension": "C5", "description": "20-step dual-view interruption immediately after Subgoal 1 completion"},
}


@dataclass(frozen=True)
class CoreTaskSpec:
    task_uid: str
    suite: str
    suite_task_index: int
    task_name: str
    instruction: str
    primary_targets: tuple[str, ...]
    allowed_receivers: tuple[str, ...]
    goal_predicates: tuple[tuple[str, ...], ...]
    c1_mode: str | None = None
    c1_objects: tuple[str, ...] = ()
    c1_candidate_shifts: tuple[tuple[float, float], ...] = ()
    c2_instruction: str | None = None
    c2_primary_targets: tuple[str, ...] = ()
    c2_allowed_receivers: tuple[str, ...] = ()
    c2_goal_predicates: tuple[tuple[str, ...], ...] = ()
    has_quartet_swapped_b: bool = False
    enable_c3: bool = False
    c3_displacement_candidates: tuple[tuple[float, float], ...] = (
        (0.08, 0.0),
        (-0.08, 0.0),
        (0.0, 0.08),
        (0.0, -0.08),
        (0.0566, 0.0566),
        (-0.0566, 0.0566),
        (0.0566, -0.0566),
        (-0.0566, -0.0566),
    )
    enable_c4: bool = False
    enable_c5a: bool = False
    enable_c5b: bool = False
    subgoal1_options: tuple[tuple[tuple[str, ...], ...], ...] = ()
    subgoal1_objects: tuple[str, ...] = ()


CORE_TASKS: tuple[CoreTaskSpec, ...] = (
    # ---------------- libero_spatial (5 tasks) ----------------
    CoreTaskSpec(
        task_uid="spatial_00_between_plate_ramekin",
        suite="libero_spatial",
        suite_task_index=0,
        task_name="pick_up_the_black_bowl_between_the_plate_and_the_ramekin_and_place_it_on_the_plate",
        instruction="Pick the akita black bowl between the plate and the ramekin and place it on the plate",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("plate_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        c1_mode="cluster_shift",
        c1_objects=("akita_black_bowl_1", "plate_1", "glazed_rim_porcelain_ramekin_1"),
        c1_candidate_shifts=((-0.10, 0.0), (0.0, -0.10), (0.10, 0.0), (-0.08, -0.07), (0.08, -0.07), (0.0, 0.10)),
        c2_instruction="Pick the akita black bowl next to the ramekin and place it on the plate",
        c2_primary_targets=("akita_black_bowl_2",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_2", "plate_1"),),
        enable_c4=True,
    ),
    CoreTaskSpec(
        task_uid="spatial_01_table_center",
        suite="libero_spatial",
        suite_task_index=1,
        task_name="pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate",
        instruction="Pick the akita black bowl from table center and place it on the plate",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("plate_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        c1_mode="cluster_shift",
        c1_objects=("akita_black_bowl_1",),
        c1_candidate_shifts=((-0.10, 0.0), (0.10, 0.0), (0.0, -0.10), (-0.08, -0.07), (0.08, -0.07), (0.0, 0.10)),
        c2_instruction="Pick the akita black bowl next to the plate and place it on the plate",
        c2_primary_targets=("akita_black_bowl_2",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_2", "plate_1"),),
    ),
    CoreTaskSpec(
        task_uid="spatial_03_next_to_cookie_box",
        suite="libero_spatial",
        suite_task_index=3,
        task_name="pick_up_the_black_bowl_next_to_the_cookie_box_and_place_it_on_the_plate",
        instruction="Pick the akita black bowl next to the cookies box and place it on the plate",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("plate_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        c1_mode="cluster_shift",
        c1_objects=("akita_black_bowl_1", "cookies_1"),
        c1_candidate_shifts=((-0.10, 0.0), (0.0, -0.10), (0.10, 0.0), (0.0, 0.10), (-0.08, -0.07), (0.08, -0.07)),
        c2_instruction="Pick the akita black bowl on the stove and place it on the plate",
        c2_primary_targets=("akita_black_bowl_2",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_2", "plate_1"),),
        enable_c4=True,
    ),
    CoreTaskSpec(
        task_uid="spatial_04_next_to_plate",
        suite="libero_spatial",
        suite_task_index=4,
        task_name="pick_up_the_black_bowl_next_to_the_plate_and_place_it_on_the_plate",
        instruction="Pick the akita black bowl next to the plate and place it on the plate",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("plate_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        c1_mode="cluster_shift",
        c1_objects=("akita_black_bowl_1", "plate_1"),
        c1_candidate_shifts=((-0.10, 0.0), (0.0, -0.10), (0.10, 0.0), (-0.08, -0.07), (0.08, -0.07), (0.0, 0.10)),
        c2_instruction="Pick the akita black bowl next to the ramekin and place it on the plate",
        c2_primary_targets=("akita_black_bowl_2",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_2", "plate_1"),),
    ),
    CoreTaskSpec(
        task_uid="spatial_05_next_to_ramekin",
        suite="libero_spatial",
        suite_task_index=5,
        task_name="pick_up_the_black_bowl_next_to_the_ramekin_and_place_it_on_the_plate",
        instruction="Pick the akita black bowl next to the ramekin and place it on the plate",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("plate_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        c1_mode="cluster_shift",
        c1_objects=("akita_black_bowl_1", "glazed_rim_porcelain_ramekin_1"),
        c1_candidate_shifts=((-0.10, 0.0), (0.0, -0.10), (0.10, 0.0), (0.0, 0.10), (-0.08, 0.07), (0.08, -0.07)),
        c2_instruction="Pick the akita black bowl next to the cookies box and place it on the plate",
        c2_primary_targets=("akita_black_bowl_2",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_2", "plate_1"),),
    ),
    # ---------------- libero_object (5 unsealed tasks: 1, 3, 4, 5, 6) ----------------
    CoreTaskSpec(
        task_uid="object_01_bbq_sauce",
        suite="libero_object",
        suite_task_index=1,
        task_name="pick_up_the_bbq_sauce_and_place_it_in_the_basket",
        instruction="Pick the bbq sauce and place it in the basket",
        primary_targets=("bbq_sauce_1",),
        allowed_receivers=("basket_1",),
        goal_predicates=(("in", "bbq_sauce_1", "basket_1_contain_region"),),
        c1_mode="xy_swap",
        c1_objects=("bbq_sauce_1", "chocolate_pudding_1"),
        c2_instruction="Pick the chocolate pudding and place it in the basket",
        c2_primary_targets=("chocolate_pudding_1",),
        c2_allowed_receivers=("basket_1",),
        c2_goal_predicates=(("in", "chocolate_pudding_1", "basket_1_contain_region"),),
        has_quartet_swapped_b=True,
    ),
    CoreTaskSpec(
        task_uid="object_03_chocolate_pudding",
        suite="libero_object",
        suite_task_index=3,
        task_name="pick_up_the_chocolate_pudding_and_place_it_in_the_basket",
        instruction="Pick the chocolate pudding and place it in the basket",
        primary_targets=("chocolate_pudding_1",),
        allowed_receivers=("basket_1",),
        goal_predicates=(("in", "chocolate_pudding_1", "basket_1_contain_region"),),
        c1_mode="xy_swap",
        c1_objects=("chocolate_pudding_1", "bbq_sauce_1"),
        c2_instruction="Pick the bbq sauce and place it in the basket",
        c2_primary_targets=("bbq_sauce_1",),
        c2_allowed_receivers=("basket_1",),
        c2_goal_predicates=(("in", "bbq_sauce_1", "basket_1_contain_region"),),
        has_quartet_swapped_b=True,
        enable_c3=True,
        enable_c4=True,
    ),
    CoreTaskSpec(
        task_uid="object_04_cream_cheese",
        suite="libero_object",
        suite_task_index=4,
        task_name="pick_up_the_cream_cheese_and_place_it_in_the_basket",
        instruction="Pick the cream cheese and place it in the basket",
        primary_targets=("cream_cheese_1",),
        allowed_receivers=("basket_1",),
        goal_predicates=(("in", "cream_cheese_1", "basket_1_contain_region"),),
        c1_mode="xy_swap",
        c1_objects=("cream_cheese_1", "alphabet_soup_1"),
        c2_instruction="Pick the alphabet soup and place it in the basket",
        c2_primary_targets=("alphabet_soup_1",),
        c2_allowed_receivers=("basket_1",),
        c2_goal_predicates=(("in", "alphabet_soup_1", "basket_1_contain_region"),),
        has_quartet_swapped_b=True,
        enable_c3=True,
    ),
    CoreTaskSpec(
        task_uid="object_05_ketchup",
        suite="libero_object",
        suite_task_index=5,
        task_name="pick_up_the_ketchup_and_place_it_in_the_basket",
        instruction="Pick the ketchup and place it in the basket",
        primary_targets=("ketchup_1",),
        allowed_receivers=("basket_1",),
        goal_predicates=(("in", "ketchup_1", "basket_1_contain_region"),),
        c1_mode="xy_swap",
        c1_objects=("ketchup_1", "bbq_sauce_1"),
        c2_instruction="Pick the bbq sauce and place it in the basket",
        c2_primary_targets=("bbq_sauce_1",),
        c2_allowed_receivers=("basket_1",),
        c2_goal_predicates=(("in", "bbq_sauce_1", "basket_1_contain_region"),),
        has_quartet_swapped_b=True,
        enable_c3=True,
    ),
    CoreTaskSpec(
        task_uid="object_06_milk",
        suite="libero_object",
        suite_task_index=6,
        task_name="pick_up_the_milk_and_place_it_in_the_basket",
        instruction="Pick the milk and place it in the basket",
        primary_targets=("milk_1",),
        allowed_receivers=("basket_1",),
        goal_predicates=(("in", "milk_1", "basket_1_contain_region"),),
        c1_mode="xy_swap",
        c1_objects=("milk_1", "cream_cheese_1"),
        c2_instruction="Pick the cream cheese and place it in the basket",
        c2_primary_targets=("cream_cheese_1",),
        c2_allowed_receivers=("basket_1",),
        c2_goal_predicates=(("in", "cream_cheese_1", "basket_1_contain_region"),),
        has_quartet_swapped_b=True,
        enable_c4=True,
    ),
    # ---------------- libero_goal (5 tasks) ----------------
    CoreTaskSpec(
        task_uid="goal_01_open_top_drawer_put_bowl",
        suite="libero_goal",
        suite_task_index=1,
        task_name="open_the_top_drawer_and_put_the_bowl_inside",
        instruction="Open the top layer of the drawer and put the bowl inside",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("wooden_cabinet_1",),
        goal_predicates=(("in", "akita_black_bowl_1", "wooden_cabinet_1_top_region"),),
        enable_c4=True,
        enable_c5a=True,
    ),
    CoreTaskSpec(
        task_uid="goal_03_put_bowl_on_plate",
        suite="libero_goal",
        suite_task_index=3,
        task_name="put_the_bowl_on_the_plate",
        instruction="Put the bowl on the plate",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("plate_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        c2_instruction="Put the bowl on the stove",
        c2_primary_targets=("akita_black_bowl_1",),
        c2_allowed_receivers=("flat_stove_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_1", "flat_stove_1_cook_region"),),
        enable_c3=True,
        enable_c4=True,
    ),
    CoreTaskSpec(
        task_uid="goal_04_put_bowl_on_stove",
        suite="libero_goal",
        suite_task_index=4,
        task_name="put_the_bowl_on_the_stove",
        instruction="Put the bowl on the stove",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("flat_stove_1",),
        goal_predicates=(("on", "akita_black_bowl_1", "flat_stove_1_cook_region"),),
        c2_instruction="Put the bowl on the plate",
        c2_primary_targets=("akita_black_bowl_1",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        enable_c3=True,
    ),
    CoreTaskSpec(
        task_uid="goal_06_put_cream_cheese_in_bowl",
        suite="libero_goal",
        suite_task_index=6,
        task_name="put_the_cream_cheese_in_the_bowl",
        instruction="Put the cream cheese on the bowl",
        primary_targets=("cream_cheese_1",),
        allowed_receivers=("akita_black_bowl_1",),
        goal_predicates=(("on", "cream_cheese_1", "akita_black_bowl_1"),),
        c2_instruction="Put the cream cheese on the plate",
        c2_primary_targets=("cream_cheese_1",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "cream_cheese_1", "plate_1"),),
        enable_c3=True,
    ),
    CoreTaskSpec(
        task_uid="goal_07_put_wine_bottle_on_rack",
        suite="libero_goal",
        suite_task_index=7,
        task_name="put_the_wine_bottle_on_the_rack",
        instruction="Put the wine bottle on the rack",
        primary_targets=("wine_bottle_1",),
        allowed_receivers=("wine_rack_1",),
        goal_predicates=(("on", "wine_bottle_1", "wine_rack_1_top_region"),),
        c2_instruction="Put the bowl on the plate",
        c2_primary_targets=("akita_black_bowl_1",),
        c2_allowed_receivers=("plate_1",),
        c2_goal_predicates=(("on", "akita_black_bowl_1", "plate_1"),),
        enable_c5a=True,
    ),
    # ---------------- libero_10 (5 two-subgoal unsealed tasks) ----------------
    CoreTaskSpec(
        task_uid="l10_00_stove_on_moka_pot",
        suite="libero_10",
        suite_task_index=0,
        task_name="KITCHEN_SCENE3_turn_on_the_stove_and_put_the_moka_pot_on_it",
        instruction="turn on the stove and put the moka pot on it",
        primary_targets=("moka_pot_1",),
        allowed_receivers=("flat_stove_1",),
        goal_predicates=(("turnon", "flat_stove_1"), ("on", "moka_pot_1", "flat_stove_1_cook_region")),
        enable_c4=True,
        enable_c5a=True,
        enable_c5b=True,
        subgoal1_options=((("turnon", "flat_stove_1"),), (("on", "moka_pot_1", "flat_stove_1_cook_region"),)),
        subgoal1_objects=("flat_stove_1", "moka_pot_1"),
    ),
    CoreTaskSpec(
        task_uid="l10_01_bowl_bottom_drawer_close",
        suite="libero_10",
        suite_task_index=1,
        task_name="KITCHEN_SCENE4_put_the_black_bowl_in_the_bottom_drawer_of_the_cabinet_and_close_it",
        instruction="put the black bowl in the bottom drawer of the cabinet and close it",
        primary_targets=("akita_black_bowl_1",),
        allowed_receivers=("white_cabinet_1",),
        goal_predicates=(("close", "white_cabinet_1_bottom_region"), ("in", "akita_black_bowl_1", "white_cabinet_1_bottom_region")),
        enable_c5a=True,
        enable_c5b=True,
        subgoal1_options=((("in", "akita_black_bowl_1", "white_cabinet_1_bottom_region"),),),
        subgoal1_objects=("akita_black_bowl_1",),
    ),
    CoreTaskSpec(
        task_uid="l10_02_mug_microwave_close",
        suite="libero_10",
        suite_task_index=2,
        task_name="KITCHEN_SCENE6_put_the_yellow_and_white_mug_in_the_microwave_and_close_it",
        instruction="put the yellow and white mug in the microwave and close it",
        primary_targets=("white_yellow_mug_1",),
        allowed_receivers=("microwave_1",),
        goal_predicates=(("in", "white_yellow_mug_1", "microwave_1_heating_region"), ("close", "microwave_1")),
        c2_instruction="put the white mug in the microwave and close it",
        c2_primary_targets=("porcelain_mug_1",),
        c2_allowed_receivers=("microwave_1",),
        c2_goal_predicates=(("in", "porcelain_mug_1", "microwave_1_heating_region"), ("close", "microwave_1")),
        enable_c4=True,
        enable_c5a=True,
        enable_c5b=True,
        subgoal1_options=((("in", "white_yellow_mug_1", "microwave_1_heating_region"),),),
        subgoal1_objects=("white_yellow_mug_1",),
    ),
    CoreTaskSpec(
        task_uid="l10_04_soup_and_cheese_basket",
        suite="libero_10",
        suite_task_index=4,
        task_name="LIVING_ROOM_SCENE1_put_both_the_alphabet_soup_and_the_cream_cheese_box_in_the_basket",
        instruction="put both the alphabet soup and the cream cheese box in the basket",
        primary_targets=("alphabet_soup_1", "cream_cheese_1"),
        allowed_receivers=("basket_1",),
        goal_predicates=(("in", "alphabet_soup_1", "basket_1_contain_region"), ("in", "cream_cheese_1", "basket_1_contain_region")),
        enable_c3=True,
        enable_c5a=True,
        enable_c5b=True,
        subgoal1_options=(
            (("in", "alphabet_soup_1", "basket_1_contain_region"),),
            (("in", "cream_cheese_1", "basket_1_contain_region"),),
        ),
        subgoal1_objects=("alphabet_soup_1", "cream_cheese_1"),
    ),
    CoreTaskSpec(
        task_uid="l10_07_two_mugs_left_right_plates",
        suite="libero_10",
        suite_task_index=7,
        task_name="LIVING_ROOM_SCENE5_put_the_white_mug_on_the_left_plate_and_put_the_yellow_and_white_mug_on_the_right_plate",
        instruction="put the white mug on the left plate and put the yellow and white mug on the right plate",
        primary_targets=("porcelain_mug_1", "white_yellow_mug_1"),
        allowed_receivers=("plate_1", "plate_2"),
        goal_predicates=(("on", "porcelain_mug_1", "plate_1"), ("on", "white_yellow_mug_1", "plate_2")),
        c1_mode="xy_swap",
        c1_objects=("porcelain_mug_1", "white_yellow_mug_1"),
        c2_instruction="put the yellow and white mug on the left plate and put the white mug on the right plate",
        c2_primary_targets=("white_yellow_mug_1", "porcelain_mug_1"),
        c2_allowed_receivers=("plate_1", "plate_2"),
        c2_goal_predicates=(("on", "white_yellow_mug_1", "plate_1"), ("on", "porcelain_mug_1", "plate_2")),
        enable_c3=True,
        enable_c5a=True,
        enable_c5b=True,
        subgoal1_options=(
            (("on", "porcelain_mug_1", "plate_1"),),
            (("on", "white_yellow_mug_1", "plate_2"),),
        ),
        subgoal1_objects=("porcelain_mug_1", "white_yellow_mug_1"),
    ),
)

DOCUMENTED_PROBE_EXCLUSIONS: tuple[dict[str, str], ...] = (
    {
        "probe": "C1_spatial",
        "excluded_tasks": "libero_goal[5 tasks], libero_10[4 fixture-coupled tasks]",
        "reason": "Fixed articulated fixtures (cabinets, microwave, stove) cannot be swapped as free joints without mutating arena geometry; C1 is evaluated on 11 independent source tasks with verifiable free-object swap or relation-preserving cluster shift.",
    },
    {
        "probe": "C2_rebind",
        "excluded_tasks": "goal_01_open_top_drawer_put_bowl, l10_00_stove_on_moka_pot, l10_01_bowl_bottom_drawer_close, l10_04_soup_and_cheese_basket",
        "reason": "Excluded where rebinding either requires an out-of-distribution compound drawer instruction or references sealed distractor objects (e.g., tomato_sauce_1 in LIVING_ROOM_SCENE1); C2 covers 16 independent source tasks across all 4 suites.",
    },
    {
        "probe": "C5b_subgoal_interrupt",
        "excluded_tasks": "libero_spatial[5], libero_object[5], libero_goal[5]",
        "reason": "Single-goal pick-and-place tasks lack two sequential BDDL goal predicates; C5b is restricted to all 5 two-subgoal libero_10 tasks to avoid meaningless progress-memory metrics (per EXPERIMENT_PLAN.md Section 1.1).",
    },
)


def _contains_sealed_keyword(text: str) -> bool:
    low = text.lower()
    return any(token in low for token in SEALED_PROMPT_STRINGS)


def assert_seal_compliance(tasks: Sequence[CoreTaskSpec] = CORE_TASKS) -> dict[str, Any]:
    """Fail loudly if any sealed holdout task (object 7-9) or prompt keyword appears."""
    assert len(tasks) == 20, f"Expected 20 core tasks, got {len(tasks)}"
    by_suite: dict[str, int] = {}
    uids: set[str] = set()
    for t in tasks:
        assert t.task_uid not in uids, f"Duplicate task_uid {t.task_uid}"
        uids.add(t.task_uid)
        by_suite[t.suite] = by_suite.get(t.suite, 0) + 1
        if t.suite == "libero_object":
            assert t.suite_task_index not in SEALED_OBJECT_TASK_INDICES, f"Sealed index touched: {t}"
            assert t.task_name not in SEALED_OBJECT_TASK_NAMES, f"Sealed task touched: {t}"
        for field_val in (
            t.task_name,
            t.instruction,
            t.c2_instruction or "",
            " ".join(t.primary_targets),
            " ".join(t.c1_objects),
            " ".join(t.c2_primary_targets),
            " ".join(" ".join(p) for p in t.goal_predicates),
            " ".join(" ".join(p) for p in t.c2_goal_predicates),
        ):
            if _contains_sealed_keyword(field_val):
                raise AssertionError(f"Sealed holdout string leaked in {t.task_uid}: {field_val!r}")
    assert by_suite == {s: 5 for s in SUITES_ORDER}, f"Unbalanced suites: {by_suite}"
    return {
        "sealed_holdout_touched": False,
        "sealed_prompt_strings_present": False,
        "num_tasks": len(tasks),
        "tasks_per_suite": by_suite,
    }


def enumerate_episodes(
    tasks: Sequence[CoreTaskSpec] = CORE_TASKS,
    init_indices: Sequence[int] = INIT_INDICES,
) -> list[dict[str, Any]]:
    """Expand the 20 core tasks into deterministic paired episode records."""
    assert_seal_compliance(tasks)
    episodes: list[dict[str, Any]] = []
    for task in tasks:
        probes = ["s0"]
        if task.c1_mode is not None:
            probes.append("C1_spatial")
        if task.has_quartet_swapped_b:
            probes.append("C1C2_swapped_B")
        if task.c2_instruction is not None:
            probes.append("C2_rebind")
        if task.enable_c3:
            probes.extend(["C3a_displacement", "C3b_grasp_slip"])
        if task.enable_c4:
            probes.extend([
                "C4a_exo_target_occl",
                "C4a_exo_bg_ctrl",
                "C4b_wrist_blackout",
                "C4c_proprio_offset",
            ])
        if task.enable_c5a:
            probes.append("C5a_transient_occl")
        if task.enable_c5b:
            probes.append("C5b_subgoal_interrupt")

        for probe in probes:
            is_c2_target = probe in ("C2_rebind", "C1C2_swapped_B")
            instruction = task.c2_instruction if is_c2_target else task.instruction
            targets = task.c2_primary_targets if is_c2_target else task.primary_targets
            receivers = task.c2_allowed_receivers if is_c2_target else task.allowed_receivers
            goals = task.c2_goal_predicates if is_c2_target else task.goal_predicates
            shortcut_goals = task.goal_predicates if probe == "C2_rebind" else ()
            assert instruction is not None
            for idx in init_indices:
                seed = 61000 + SUITES_ORDER.index(task.suite) * 1000 + task.suite_task_index * 50 + int(idx)
                ep_id = f"{task.task_uid}__init{idx}__{probe}"
                episodes.append({
                    "episode_id": ep_id,
                    "pair_group_id": f"{task.task_uid}__init{idx}",
                    "task_uid": task.task_uid,
                    "suite": task.suite,
                    "suite_task_index": task.suite_task_index,
                    "task_name": task.task_name,
                    "init_index": int(idx),
                    "seed": int(seed),
                    "max_steps": SUITE_MAX_STEPS[task.suite],
                    "probe": probe,
                    "dimension": PROBE_FAMILIES[probe]["dimension"],
                    "instruction": instruction,
                    "primary_targets": list(targets),
                    "allowed_receivers": list(receivers),
                    "goal_predicates": [list(p) for p in goals],
                    "shortcut_goal_predicates": [list(p) for p in shortcut_goals],
                    "c1_mode": task.c1_mode if probe in ("C1_spatial", "C1C2_swapped_B") else None,
                    "c1_objects": list(task.c1_objects) if probe in ("C1_spatial", "C1C2_swapped_B") else [],
                    "c1_candidate_shifts": [list(s) for s in task.c1_candidate_shifts]
                    if probe in ("C1_spatial", "C1C2_swapped_B")
                    else [],
                    "c3_displacement_candidates": [list(s) for s in task.c3_displacement_candidates]
                    if probe == "C3a_displacement"
                    else [],
                    "subgoal1_options": [[list(p) for p in opt] for opt in task.subgoal1_options]
                    if probe == "C5b_subgoal_interrupt"
                    else [],
                    "subgoal1_objects": list(task.subgoal1_objects)
                    if probe == "C5b_subgoal_interrupt"
                    else [],
                })
    return episodes


def suite_coverage_summary(tasks: Sequence[CoreTaskSpec] = CORE_TASKS) -> dict[str, Any]:
    """Summarize independent source-task denominators per probe and suite."""
    episodes = enumerate_episodes(tasks)
    probe_tasks: dict[str, set[str]] = {}
    probe_suites: dict[str, set[str]] = {}
    probe_ep_counts: dict[str, int] = {}
    for ep in episodes:
        p = ep["probe"]
        probe_tasks.setdefault(p, set()).add(ep["task_uid"])
        probe_suites.setdefault(p, set()).add(ep["suite"])
        probe_ep_counts[p] = probe_ep_counts.get(p, 0) + 1
    per_probe = {
        p: {
            "dimension": PROBE_FAMILIES[p]["dimension"],
            "independent_source_tasks": len(probe_tasks.get(p, set())),
            "suites_covered": sorted(probe_suites.get(p, set())),
            "episodes_per_model": probe_ep_counts.get(p, 0),
        }
        for p in PROBE_FAMILIES
        if p in probe_ep_counts
    }
    payload = {
        "schema_version": SCHEMA_VERSION,
        "control_hz": CONTROL_HZ,
        "settle_steps": SETTLE_STEPS,
        "suite_max_steps": dict(SUITE_MAX_STEPS),
        "init_indices": list(INIT_INDICES),
        "seal_audit": assert_seal_compliance(tasks),
        "total_episodes_per_model": len(episodes),
        "per_probe": per_probe,
        "documented_exclusions": list(DOCUMENTED_PROBE_EXCLUSIONS),
        "tasks": [asdict(t) for t in tasks],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload["spec_sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload

