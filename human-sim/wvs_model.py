"""
WVS-Grounded Behavioral Decision Model
---------------------------------------
Replaces the LLM decision loop with action probabilities derived from
2,415 real Turkish respondents (World Values Survey Wave 7, 2018).

Variables used:
  Q211  — Attended lawful demonstrations (1=done, 2=might, 3=never)
  Q209  — Signed a petition
  Q213  — Other acts of protest
  Q71   — Trust: government
  Q72   — Trust: parliament
  Q73   — Trust: political parties
  Q74   — Trust: civil service
  Q47   — Savings behavior (1=saved, 2=got by, 3=spent savings, 4=borrowed)
  Q50   — Financial satisfaction (1-10)
  Q288  — Income decile (1-10) → mapped to quintile
  Q260  — Sex
  Q262  — Age
"""

import csv
import os
import random
from dataclasses import dataclass, field

_WVS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "WVS_Wave_7_Turkey_Csv_v5.1.csv")

MISSING = {"-1", "-2", "-3", "-4", "-5", ""}


def _safe(row, col, default=-1.0):
    v = row.get(col, "")
    if v in MISSING:
        return default
    try:
        return float(v)
    except ValueError:
        return default


def _decile_to_quintile(decile: float) -> int:
    """Map income decile (1-10) to quintile (1-5)."""
    if decile <= 0:
        return 3  # unknown → median
    return min(5, max(1, int((decile - 1) // 2) + 1))


@dataclass
class QuintileProfile:
    """Behavioral parameters derived from WVS respondents in this quintile."""
    quintile: int
    n: int = 0

    # Protest propensity: % who have done OR might do lawful demonstrations (Q211)
    protest_propensity: float = 0.0
    # Petition / soft collective action (Q209)
    soft_action_propensity: float = 0.0
    # Other protest (Q213) — broader activism
    activism_propensity: float = 0.0

    # Institutional trust: 0=no trust, 1=full trust
    # derived from Q71-Q74 (scale 1=great deal .. 4=none, inverted)
    institutional_trust: float = 0.5

    # Savings consciousness: % who saved money last year (Q47==1)
    savings_consciousness: float = 0.2
    # Financial distress: % who spent savings or borrowed (Q47 >= 3)
    distress_rate: float = 0.3
    # Financial satisfaction mean (1-10, higher = better)
    fin_satisfaction: float = 5.0

    # Migration baseline: % who have done extreme political actions (Q214)
    migration_propensity: float = 0.05


def _compute_quintile_profiles(rows: list) -> dict:
    """Aggregate WVS respondents into per-quintile behavioral profiles."""
    buckets: dict[int, list] = {q: [] for q in range(1, 6)}

    for row in rows:
        decile = _safe(row, "Q288")
        if decile <= 0:
            continue
        q = _decile_to_quintile(decile)
        buckets[q].append(row)

    profiles = {}
    for q, recs in buckets.items():
        n = len(recs)
        if n == 0:
            profiles[q] = QuintileProfile(quintile=q)
            continue

        # --- Protest (Q211: 1=done, 2=might, 3=never) ---
        q211 = [_safe(r, "Q211") for r in recs if _safe(r, "Q211") > 0]
        protest_prop = sum(1 for v in q211 if v in (1, 2)) / max(len(q211), 1)

        # --- Soft action / petition (Q209) ---
        q209 = [_safe(r, "Q209") for r in recs if _safe(r, "Q209") > 0]
        soft_prop = sum(1 for v in q209 if v in (1, 2)) / max(len(q209), 1)

        # --- Other activism (Q213) ---
        q213 = [_safe(r, "Q213") for r in recs if _safe(r, "Q213") > 0]
        activism_prop = sum(1 for v in q213 if v in (1, 2)) / max(len(q213), 1)

        # --- Institutional trust (Q71-Q74, 1=great deal .. 4=none) ---
        trust_vals = []
        for r in recs:
            t_vals = [_safe(r, f"Q{c}") for c in [71, 72, 73, 74]
                      if _safe(r, f"Q{c}") > 0]
            if t_vals:
                # Invert: 1→1.0, 4→0.0
                trust_vals.append((5 - sum(t_vals) / len(t_vals)) / 4.0)
        inst_trust = sum(trust_vals) / max(len(trust_vals), 1)

        # --- Savings behavior (Q47) ---
        q47 = [_safe(r, "Q47") for r in recs if _safe(r, "Q47") > 0]
        savings_con = sum(1 for v in q47 if v == 1) / max(len(q47), 1)
        distress = sum(1 for v in q47 if v >= 3) / max(len(q47), 1)

        # --- Financial satisfaction (Q50, 1-10) ---
        q50 = [_safe(r, "Q50") for r in recs if _safe(r, "Q50") >= 1]
        fin_sat = sum(q50) / max(len(q50), 1)

        # --- Migration proxy (Q214: unofficial strikes / extreme action) ---
        q214 = [_safe(r, "Q214") for r in recs if _safe(r, "Q214") > 0]
        mig_prop = sum(1 for v in q214 if v == 1) / max(len(q214), 1)

        profiles[q] = QuintileProfile(
            quintile=q,
            n=n,
            protest_propensity=round(protest_prop, 4),
            soft_action_propensity=round(soft_prop, 4),
            activism_propensity=round(activism_prop, 4),
            institutional_trust=round(inst_trust, 4),
            savings_consciousness=round(savings_con, 4),
            distress_rate=round(distress, 4),
            fin_satisfaction=round(fin_sat, 3),
            migration_propensity=round(mig_prop, 4),
        )

    return profiles


class WVSDecisionModel:
    """
    Behavioral decision model grounded in WVS Turkey 2018 data.
    Replaces LLM query with probability-weighted action sampling.
    """

    def __init__(self, csv_path: str = _WVS_PATH):
        self.profiles: dict[int, QuintileProfile] = {}
        self._load(csv_path)

    def _load(self, path: str):
        rows = []
        with open(path, encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                rows.append(row)
        self.profiles = _compute_quintile_profiles(rows)
        print(f"[WVS] Loaded {sum(p.n for p in self.profiles.values())} respondents "
              f"across 5 quintiles from Turkey 2018 survey.")
        for q, p in self.profiles.items():
            print(f"  Q{q} (n={p.n}): protest={p.protest_propensity:.1%}, "
                  f"trust={p.institutional_trust:.1%}, "
                  f"distress={p.distress_rate:.1%}, "
                  f"savings={p.savings_consciousness:.1%}")

    def get_action_probabilities(self, observation: dict, profile: dict) -> dict:
        """
        Returns a probability distribution over 12 actions.

        Combines:
          - WVS-derived base rates for this income quintile
          - Situational modulation from current simulation observation
          - Agent-level Granovetter threshold from profile
        """
        q = observation.get("income_quintile", 3)
        wvs = self.profiles.get(q, self.profiles[3])

        # ── Situational signals ───────────────────────────────────────
        fin_gap = observation.get("financial_gap_weekly_tl", 0)
        weekly_inc = max(observation.get("weekly_income_tl", 1), 1)
        fin_pressure = max(0.0, -fin_gap / weekly_inc)   # 0-1, higher = worse

        savings_weeks = observation.get("savings_weeks_remaining", 10.0)
        inflation = observation.get("inflation_multiplier", 1.0)
        inflation_shock = max(0.0, inflation - 1.0)      # 0-2.5 range

        gov_aid = observation.get("gov_aid_active", False)
        lost_job = observation.get("lost_job", False)
        savings_trend = observation.get("savings_trend", "stable")
        stress = observation.get("stress_level", 0.1)
        tick = observation.get("tick", 1)

        neighbor_protest_pct = observation.get("neighbor_protest_pct", 0.0)
        granovetter_threshold = profile.get("granovetter_threshold", 0.5)

        # ── Action probability computation ────────────────────────────

        # PROTEST — WVS base × Granovetter cascade × stress amplifier
        # Only fires if neighbor_protest_pct exceeds agent's threshold
        granovetter_met = 1.0 if neighbor_protest_pct >= granovetter_threshold else (
            neighbor_protest_pct / max(granovetter_threshold, 0.01)
        ) ** 2
        protest_prob = (
            wvs.protest_propensity
            * granovetter_met
            * (1.0 + stress * 0.5)
            * (1.0 + fin_pressure * 0.3)
            * (1.5 if lost_job else 1.0)
        )

        # PLAN_MIGRATE — extreme distress + low trust + late ticks
        migrate_prob = (
            wvs.migration_propensity
            * fin_pressure
            * (1.0 - wvs.institutional_trust)
            * (1.0 + tick / 30.0)
            * (2.0 if lost_job else 1.0)
        )

        # COMPLY — trust × government signal × early-crisis window
        # Decays over time (ASSOCC compliance decay model)
        compliance_decay = max(0.0, 1.0 - tick / 25.0)
        comply_prob = (
            wvs.institutional_trust
            * compliance_decay
            * (1.5 if gov_aid else 0.5)
            * (1.0 - fin_pressure * 0.4)
        )

        # PROTECT_SAVINGS — savings-conscious agents × declining trend
        savings_factor = 1.8 if savings_trend == "declining" else (
            0.8 if savings_trend == "growing" else 1.0
        )
        protect_prob = (
            wvs.savings_consciousness
            * savings_factor
            * (1.0 + inflation_shock * 0.4)
            * (0.5 if savings_weeks > 20 else 1.5 if savings_weeks < 4 else 1.0)
        )

        # CUT_* — financial pressure drives spending cuts
        # Q1-Q2 (low income): cut transport/other before food (TÜİK validated)
        # Q4-Q5 (high income): more flexibility, cut other first
        cut_base = fin_pressure * (1.0 + inflation_shock * 0.3)
        if q <= 2:
            cut_food_prob = cut_base * 0.15      # protect food
            cut_transport_prob = cut_base * 0.45
            cut_other_prob = cut_base * 0.40
        elif q == 3:
            cut_food_prob = cut_base * 0.25
            cut_transport_prob = cut_base * 0.35
            cut_other_prob = cut_base * 0.40
        else:
            cut_food_prob = cut_base * 0.15
            cut_transport_prob = cut_base * 0.30
            cut_other_prob = cut_base * 0.55

        # SEEK_EXTRA_INCOME — moderate distress, not yet desperate
        seek_prob = (
            fin_pressure * 0.4
            * (1.0 if q >= 3 else 0.6)   # lower-income have fewer options
            * (1.0 - fin_pressure * 0.3)  # too desperate → other actions
        )

        # HELP_NEIGHBOR — social solidarity, drops under severe distress
        help_prob = (
            (1.0 - wvs.distress_rate) * 0.15
            * max(0.0, 1.0 - fin_pressure * 1.5)
            * (1.0 + wvs.soft_action_propensity * 0.2)
        )

        # ASK_HELP — high distress, used savings/borrowed
        ask_prob = (
            wvs.distress_rate * 0.3
            * fin_pressure
            * (2.0 if lost_job else 1.0)
        )

        # STOCKPILE — inflation fear + moderate savings
        stockpile_prob = (
            inflation_shock * 0.2
            * (1.0 if savings_weeks > 2 else 0.2)
            * (1.5 if inflation > 1.5 else 0.5)
        )

        # NO_CHANGE — low pressure default
        no_change_prob = max(0.0, 0.4 - fin_pressure * 0.5 - stress * 0.3)

        raw = {
            "PROTEST":           max(0.0, protest_prob),
            "PLAN_MIGRATE":      max(0.0, migrate_prob),
            "COMPLY":            max(0.0, comply_prob),
            "PROTECT_SAVINGS":   max(0.0, protect_prob),
            "CUT_FOOD":          max(0.0, cut_food_prob),
            "CUT_TRANSPORT":     max(0.0, cut_transport_prob),
            "CUT_OTHER":         max(0.0, cut_other_prob),
            "SEEK_EXTRA_INCOME": max(0.0, seek_prob),
            "HELP_NEIGHBOR":     max(0.0, help_prob),
            "ASK_HELP":          max(0.0, ask_prob),
            "STOCKPILE":         max(0.0, stockpile_prob),
            "NO_CHANGE":         max(0.0, no_change_prob),
        }

        total = sum(raw.values())
        if total <= 0:
            return {a: 1/12 for a in raw}

        return {a: v / total for a, v in raw.items()}

    def sample_action(self, observation: dict, profile: dict,
                      rng: random.Random) -> tuple[str, str]:
        """
        Sample an action from WVS-grounded probabilities.
        Returns (action, reason_string).
        """
        probs = self.get_action_probabilities(observation, profile)

        actions = list(probs.keys())
        weights = [probs[a] for a in actions]

        r = rng.random()
        cumulative = 0.0
        chosen = actions[-1]
        for action, weight in zip(actions, weights):
            cumulative += weight
            if r <= cumulative:
                chosen = action
                break

        q = observation.get("income_quintile", 3)
        wvs = self.profiles.get(q, self.profiles[3])
        gap = observation.get("financial_gap_weekly_tl", 0)
        inc = max(observation.get("weekly_income_tl", 1), 1)
        fp = max(0.0, -gap / inc)
        reason = (
            f"WVS-grounded (Q{q}, protest={wvs.protest_propensity:.0%}, "
            f"trust={wvs.institutional_trust:.0%}, fin_pressure={fp:.0%})"
        )
        return chosen, reason


# Singleton — loaded once at import
_MODEL: WVSDecisionModel | None = None


def get_model() -> WVSDecisionModel:
    global _MODEL
    if _MODEL is None:
        _MODEL = WVSDecisionModel()
    return _MODEL
