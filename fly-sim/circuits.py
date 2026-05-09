"""
FlyWire connectome-derived behavioral circuit rules.

Sources:
  - Dorkenwald et al., 2024, Nature  (FlyWire connectome)
  - Shiu et al., 2024
  - Seeds et al., 2014  (grooming hierarchy)

Each circuit is stored both as a structured dict (for programmatic use)
and as an English IF-THEN rule string (for LLM prompts).
"""

# ---------------------------------------------------------------------------
# Structured circuit data
# ---------------------------------------------------------------------------

CIRCUITS = {
    "escape": {
        "pathway": "Visual looming → Giant Fiber neurons (GF) → tergotrochanteral motor neuron (TTMn) → jump/flight",
        "threshold": "ANY predator_visible == True",
        "action": "ESCAPE",
        "priority": 1,
        "notes": "Fastest circuit in fly brain (~5 ms biological latency). Overrides ALL other behaviors unconditionally.",
    },
    "grooming": {
        "pathway": "Mechanosensory neurons (dust/debris) → antennal grooming descending neurons (aDN1, aDN2) → front-leg motor pattern",
        "threshold": "dust_level >= 4",
        "action": "GROOM",
        "priority": 2,
        "sub_hierarchy": ["head", "antennae", "wings", "body"],
        "notes": "Priority: head grooming > wing grooming > body grooming (Seeds et al., 2014). Interrupts feeding.",
    },
    "feeding": {
        "pathway": "Gr5a+ gustatory neurons (sugar) → SEZ interneurons → proboscis motor neurons (MN9, MN10)",
        "inhibitor": "Gr66a+ bitter neurons INHIBIT this pathway",
        "threshold": "sugar_nearby == True AND bitter_detected == False AND hunger_level >= 4",
        "action": "FEED",
        "priority": 3,
        "notes": "Proboscis extension reflex. Bitter compounds suppress feeding via lateral inhibition.",
    },
    "locomotion": {
        "pathway": "Descending neurons DNa01, DNa02 → walking motor pattern",
        "default": True,
        "action": "WALK",
        "priority": 5,
        "notes": "Default state. Hunger modulates directionality: high hunger → directed walk toward food odor.",
    },
    "social_aggression": {
        "pathway": "P1 neurons (fruitless+) → male aggressive lunge motor pattern",
        "threshold": "nearby_flies >= 1 AND resource_competition == True",
        "action": "APPROACH_FLY or AVOID_FLY",
        "priority": 4,
        "notes": "Males (fruitless+) show territorial lunging. Females show avoidance. Mediated by P1 neuron activation.",
    },
}

# ---------------------------------------------------------------------------
# Priority hierarchy (lower number = higher priority)
# ---------------------------------------------------------------------------

BEHAVIOR_PRIORITY = {
    "ESCAPE":       1,
    "GROOM":        2,
    "FEED":         3,
    "APPROACH_FLY": 4,
    "AVOID_FLY":    4,
    "WALK":         5,
    "IDLE":         6,
}

# ---------------------------------------------------------------------------
# IF-THEN rule strings for the constrained-agent system prompt
# ---------------------------------------------------------------------------

CIRCUIT_RULES_TEXT = """
BEHAVIORAL RULES (derived from Drosophila neural circuits):

RULE 1 — ESCAPE [HIGHEST PRIORITY, overrides everything]:
  IF a predator is visible THEN immediately perform ESCAPE (jump/flight takeoff).
  This response is involuntary and instant. Nothing overrides it.

RULE 2 — GROOMING [second priority]:
  IF dust_level >= 4 THEN perform GROOM.
  Groom in this order: head first, then antennae, then wings, then body.
  This overrides feeding. Only escape overrides grooming.

RULE 3 — FEEDING [third priority]:
  IF sugar is nearby AND no bitter substance detected AND hunger_level >= 4
  THEN extend proboscis and FEED.
  IF bitter is detected THEN do NOT feed regardless of hunger or sugar.
  Feeding motivation scales with hunger: higher hunger = stronger drive.

RULE 4 — SOCIAL INTERACTION [fourth priority]:
  IF other flies are nearby AND competing for resources:
    - Male: perform APPROACH_FLY (territorial aggression, lunge behavior).
    - Female: perform AVOID_FLY.
  If no resource competition, approach for social contact or ignore.

RULE 5 — LOCOMOTION [default / lowest priority]:
  Default behavior is WALK to explore.
  If hunger_level >= 6, walk TOWARD the food_direction (directed search).
  If no food detected and hunger is low, walk randomly (exploration).

PRIORITY ORDER: ESCAPE > GROOM > FEED > SOCIAL > WALK > IDLE

Apply the HIGHEST-PRIORITY rule whose conditions are met.
""".strip()

# ---------------------------------------------------------------------------
# Known Drosophila behavioral benchmarks (for analysis comparison)
# ---------------------------------------------------------------------------

DROSOPHILA_BENCHMARKS = {
    "grooming_pct":          30.0,   # ~30% of waking time (Seeds et al., 2014)
    "escape_override_pct":  100.0,   # escape always fires when predator present
    "feeding_hunger_corr":    True,  # feeding increases with hunger (qualitative)
    "head_first_grooming":    True,  # head groomed before body parts
    "approach_food_hungry":   True,  # directed locomotion to food when hungry
    "bitter_rejection_pct":  100.0,  # bitter always suppresses feeding
}
