"""
cognitive_load.py — Mullainathan & Shafir (2013) scarcity mindset / cognitive bandwidth degradation.

Key insight: severe financial stress shrinks cognitive bandwidth. Agents make worse decisions,
tunnel-focus on immediate problems, discount the future more heavily, and shift from
System 2 (deliberate) to System 1 (impulsive/heuristic) thinking.

References:
  - Mullainathan, S. & Shafir, E. (2013). Scarcity: Why Having Too Little Means So Much.
    Henry Holt and Company. Chapter 4: "The Bandwidth Tax".
  - Laibson, D. (1997). Golden eggs and hyperbolic discounting. Quarterly Journal of Economics,
    112(2), 443-478.  [quasi-hyperbolic discount parameter β ≈ 0.7 under normal conditions]

Key parameter values from research:
  - β_normal    ≈ 0.7  (Laibson 1997 — standard present-bias parameter)
  - β_scarcity  ≈ 0.25 (Mullainathan & Shafir 2013 — under severe scarcity)
  - Bandwidth collapse threshold: ~40% income shortfall (Mullainathan & Shafir 2013, Chapter 4)
  - Q1-Q2 agents reach scarcity threshold faster due to lower financial buffer
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Constants derived from research
# ---------------------------------------------------------------------------

BETA_NORMAL: float = 0.70    # Laibson (1997) quasi-hyperbolic discount β, no scarcity
BETA_SCARCITY: float = 0.25  # Mullainathan & Shafir (2013) β under severe scarcity

# Financial pressure threshold at which bandwidth begins to collapse sharply.
# Corresponds to ~40% income shortfall from Mullainathan & Shafir (2013, Ch. 4).
COLLAPSE_THRESHOLD_BASE: float = 0.40

# Quintile-specific offsets — lower-income quintiles have smaller buffers and
# reach the collapse threshold sooner.
QUINTILE_THRESHOLD_OFFSETS: dict[int, float] = {
    1: -0.15,  # Q1: hits collapse at ~25% shortfall
    2: -0.08,  # Q2: hits collapse at ~32% shortfall
    3:  0.00,  # Q3: baseline
    4:  0.05,  # Q4: slightly more buffer
    5:  0.10,  # Q5: most buffer
}

# Bandwidth below which tunnel focus activates
TUNNEL_FOCUS_THRESHOLD: float = 0.30

# Actions considered "future-oriented" (discounted by present_bias_beta)
FUTURE_ORIENTED_ACTIONS: frozenset[str] = frozenset({
    "PLAN_MIGRATE",
    "PROTECT_SAVINGS",
    "SEEK_EXTRA_INCOME",
})

# Actions considered "impulsive/immediate" (amplified by system1_dominance)
SYSTEM1_ACTIONS: frozenset[str] = frozenset({
    "CUT_FOOD",
    "ASK_HELP",
    "NO_CHANGE",
})


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------

@dataclass
class CognitiveBandwidth:
    """
    Snapshot of an agent's cognitive state under financial stress.

    Attributes
    ----------
    bandwidth : float
        Available cognitive capacity [0.0, 1.0].
        1.0 = full capacity; 0.0 = complete bandwidth collapse.
    present_bias_beta : float
        Quasi-hyperbolic discount β [0.25, 0.70].
        Under scarcity, β drops toward BETA_SCARCITY ≈ 0.25,
        meaning the agent heavily discounts future payoffs.
        (Laibson 1997; Mullainathan & Shafir 2013)
    system1_dominance : float
        Share of decisions driven by System 1 (impulsive, heuristic) vs.
        System 2 (deliberate, analytical). 0.0 = pure System 2, 1.0 = pure System 1.
    tunnel_focus : Optional[str]
        If bandwidth < TUNNEL_FOCUS_THRESHOLD, the agent tunnels on a single
        urgent action. Typically "CUT_FOOD" (primary survival) or "ASK_HELP"
        (social support). None when bandwidth is sufficient.
    """
    bandwidth: float = 1.0
    present_bias_beta: float = BETA_NORMAL
    system1_dominance: float = 0.0
    tunnel_focus: Optional[str] = None


# ---------------------------------------------------------------------------
# compute_bandwidth
# ---------------------------------------------------------------------------

def compute_bandwidth(
    stress: float,
    fin_pressure: float,
    savings_weeks: float,
    quintile: int,
) -> CognitiveBandwidth:
    """
    Compute an agent's cognitive bandwidth state.

    Parameters
    ----------
    stress : float
        Psychological stress level [0.0, 1.0].
    fin_pressure : float
        Financial pressure expressed as negative income gap / income [0.0, 1.0].
        0.0 = income meets expenses exactly; 1.0 = income fully covers nothing.
        Corresponds to Mullainathan & Shafir (2013) "bandwidth tax" intensity.
    savings_weeks : float
        Weeks of expenses covered by current savings. 0 = no buffer whatsoever.
    quintile : int
        Income quintile [1, 5]. Q1 = lowest income; Q5 = highest.

    Returns
    -------
    CognitiveBandwidth
        Computed cognitive state for this tick.

    Notes
    -----
    Bandwidth collapse is modelled as a logistic (sigmoid) drop centred on the
    quintile-adjusted financial pressure threshold.  This captures the "near-miss"
    sharpness described in Mullainathan & Shafir (2013, Chapter 4) — the collapse
    is not gradual; it snaps once the agent enters the scarcity zone.

    The effective collapse threshold is shifted downward for Q1-Q2 agents because
    they carry thinner financial buffers and enter the scarcity mindset at smaller
    shortfalls.
    """
    # Clamp inputs
    stress = max(0.0, min(1.0, stress))
    fin_pressure = max(0.0, min(1.0, fin_pressure))
    savings_weeks = max(0.0, savings_weeks)
    quintile = max(1, min(5, quintile))

    # Savings contribute a protective cushion: up to 4 weeks provides notable relief.
    savings_relief = min(savings_weeks / 4.0, 1.0) * 0.20

    # Effective financial pressure after savings cushion
    effective_fp = max(0.0, fin_pressure - savings_relief)

    # Quintile-adjusted collapse threshold
    threshold = COLLAPSE_THRESHOLD_BASE + QUINTILE_THRESHOLD_OFFSETS.get(quintile, 0.0)
    threshold = max(0.10, threshold)  # floor: even Q1 has some resilience

    # Logistic collapse around threshold — steepness k=16 gives a sharp but
    # not instantaneous drop, matching the "near-miss" phenomenology.
    k = 16.0
    fp_component = 1.0 / (1.0 + math.exp(-k * (effective_fp - threshold)))

    # Stress contributes an independent degradation path
    stress_component = stress ** 1.5  # accelerates at high stress

    # Combine: bandwidth is reduced by both pressure and stress
    raw_degradation = 0.65 * fp_component + 0.35 * stress_component
    bandwidth = max(0.0, min(1.0, 1.0 - raw_degradation))

    # Present-bias beta: interpolate between BETA_NORMAL and BETA_SCARCITY
    # As bandwidth drops to 0, beta approaches BETA_SCARCITY.
    present_bias_beta = BETA_SCARCITY + (BETA_NORMAL - BETA_SCARCITY) * bandwidth

    # System 1 dominance: mirrors bandwidth loss
    # At bandwidth=1 → system1=0; at bandwidth=0 → system1≈1
    system1_dominance = 1.0 - bandwidth

    # Tunnel focus: activated when bandwidth drops below threshold
    tunnel_focus: Optional[str] = None
    if bandwidth < TUNNEL_FOCUS_THRESHOLD:
        # Choose tunnel target: food deprivation (high fin_pressure) vs. social help
        if fin_pressure >= 0.7:
            tunnel_focus = "CUT_FOOD"
        else:
            tunnel_focus = "ASK_HELP"

    return CognitiveBandwidth(
        bandwidth=round(bandwidth, 4),
        present_bias_beta=round(present_bias_beta, 4),
        system1_dominance=round(system1_dominance, 4),
        tunnel_focus=tunnel_focus,
    )


# ---------------------------------------------------------------------------
# apply_bandwidth_to_probs
# ---------------------------------------------------------------------------

def apply_bandwidth_to_probs(
    raw_probs: dict[str, float],
    bw: CognitiveBandwidth,
) -> dict[str, float]:
    """
    Distort action probability distribution according to cognitive bandwidth state.

    If bandwidth > 0.7, the agent operates at full rational capacity and
    raw_probs are returned unchanged (a copy).

    Otherwise, three ordered transformations are applied:

    1. **Present bias** (Mullainathan & Shafir 2013 / Laibson 1997):
       Future-oriented actions (PLAN_MIGRATE, PROTECT_SAVINGS, SEEK_EXTRA_INCOME)
       are multiplied by `present_bias_beta`.  Since beta < 1, their probability
       mass shrinks — the agent can no longer invest cognitive effort in long-horizon
       planning.

    2. **System 1 amplification**:
       Impulsive / immediate actions (CUT_FOOD, ASK_HELP, NO_CHANGE) are multiplied
       by (1 + system1_dominance * 0.5).  As System 1 dominance grows, heuristic
       reactions become increasingly over-represented.

    3. **Tunnel focus**:
       If tunnel_focus is set, an additive 0.30 bonus is applied directly to that
       action's probability before renormalization.  This simulates attentional
       capture — the agent can think of almost nothing else.

    A final L1 renormalization ensures the distribution sums to 1.0.

    Parameters
    ----------
    raw_probs : dict[str, float]
        Original action probabilities (need not sum to 1.0, but values must be ≥ 0).
    bw : CognitiveBandwidth
        Current bandwidth state computed by `compute_bandwidth`.

    Returns
    -------
    dict[str, float]
        Adjusted probabilities, summing to 1.0.
    """
    # At high bandwidth: rational agent, no distortion
    if bw.bandwidth > 0.7:
        # Return a copy so caller cannot mutate the original
        total = sum(raw_probs.values())
        if total <= 0.0:
            n = len(raw_probs)
            return {k: 1.0 / n for k in raw_probs} if n > 0 else {}
        return {k: v / total for k, v in raw_probs.items()}

    # Work on a mutable copy
    probs: dict[str, float] = dict(raw_probs)

    # --- Transformation 1: Present bias ---
    for action in FUTURE_ORIENTED_ACTIONS:
        if action in probs:
            probs[action] = probs[action] * bw.present_bias_beta

    # --- Transformation 2: System 1 amplification ---
    amplifier = 1.0 + bw.system1_dominance * 0.5
    for action in SYSTEM1_ACTIONS:
        if action in probs:
            probs[action] = probs[action] * amplifier

    # --- Transformation 3: Tunnel focus ---
    if bw.tunnel_focus is not None:
        if bw.tunnel_focus in probs:
            probs[bw.tunnel_focus] = probs[bw.tunnel_focus] + 0.30
        else:
            # Action not present in original dict — add it
            probs[bw.tunnel_focus] = 0.30

    # --- Renormalize ---
    total = sum(probs.values())
    if total <= 0.0:
        n = len(probs)
        return {k: 1.0 / n for k in probs} if n > 0 else {}
    return {k: round(v / total, 6) for k, v in probs.items()}
