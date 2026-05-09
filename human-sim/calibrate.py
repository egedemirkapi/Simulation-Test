"""
Genetic Algorithm Calibration Pipeline
=======================================
Automatically tunes behavioral parameters in behavioral_model.py to minimize
prediction error against Turkey 2023 historical ground truth.

Based on methodology from Grundetjern & Agder (2025), which improved model
accuracy from 60.4% to 78.5% via automated parameter calibration.

Usage:
    python calibrate.py              # Full calibration: 20 pop, 30 generations
    python calibrate.py --quick      # Quick test: 10 pop, 5 generations

Integration with behavioral_model.py:
    After calibration, load best parameters with:

        from calibrate import load_calibrated_params
        params = load_calibrated_params()
        # params is a dict matching PARAM_RANGES keys

    To wire these params into a live simulation run, use inject_params() before
    calling run_wvs():

        from calibrate import inject_params, restore_params
        inject_params(params)
        log_path = run_wvs(scenario_path=..., run_id="calibrated")
        restore_params()
"""

import argparse
import contextlib
import io
import json
import os
import random
import sys
import tempfile

# ── Optional numpy (fall back to pure-Python if unavailable) ─────────────────
try:
    import numpy as _np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False


# ─────────────────────────────────────────────────────────────────────────────
# GROUND TRUTH TARGETS  (Turkey 2023 historical data)
# ─────────────────────────────────────────────────────────────────────────────

GROUND_TRUTH = {
    "first_protest_tick":    {"target": 13, "range": (10, 16), "weight": 2.0},
    "migration_pct":         {"target": 27, "range": (22, 32), "weight": 1.5},
    "compliance_tick_decay": {"target": 20, "range": (15, 25), "weight": 1.0},
    "q1_food_cut_pct":       {"target": 12, "range": (5,  20), "weight": 1.0},
    "q5_transport_cut_pct":  {"target": 35, "range": (25, 45), "weight": 1.0},
}

# ─────────────────────────────────────────────────────────────────────────────
# PARAMETER SEARCH SPACE  (the "genome")
# ─────────────────────────────────────────────────────────────────────────────

PARAM_RANGES = {
    "protest_time_gate_start":    (5,  12),
    "protest_inflation_floor":    (0.3, 0.8),
    "migration_savings_threshold": (1.0, 4.0),
    "comply_decay_rate":          (0.02, 0.08),
    "fin_pressure_scale":         (0.5, 2.0),
    "stress_protest_weight":      (0.02, 0.08),
    "food_protection_q12":        (0.3, 0.8),
    "migration_trust_penalty":    (0.3, 0.8),
    "spontaneous_protest_base":   (0.005, 0.03),
    "no_change_base":             (0.15, 0.5),
    "help_neighbor_solidarity":   (0.1, 0.6),
    "income_extra_q5_boost":      (0.5, 1.5),
}

# Default parameter values  (reflect the hardcoded constants in behavioral_model.py)
DEFAULT_PARAMS = {
    "protest_time_gate_start":    8,
    "protest_inflation_floor":    0.5,
    "migration_savings_threshold": 2.0,
    "comply_decay_rate":          1 / 25,   # ≈ 0.04
    "fin_pressure_scale":         1.0,
    "stress_protest_weight":      0.04,
    "food_protection_q12":        0.4,      # (1.0 - food_priority) * 0.4 at q<=2
    "migration_trust_penalty":    0.6,
    "spontaneous_protest_base":   0.015,
    "no_change_base":             0.35,
    "help_neighbor_solidarity":   0.4,
    "income_extra_q5_boost":      1.0,
}

# ─────────────────────────────────────────────────────────────────────────────
# SCRIPT PATHS
# ─────────────────────────────────────────────────────────────────────────────

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_RESULTS_DIR = os.path.join(_SCRIPT_DIR, "results")
_CALIBRATED_PATH = os.path.join(_RESULTS_DIR, "calibrated_params.json")
_SCENARIO_PATH = os.path.join(_SCRIPT_DIR, "scenarios", "turkey_economic_crisis.json")


# ─────────────────────────────────────────────────────────────────────────────
# PARAMETER INJECTION / MONKEY-PATCH
# ─────────────────────────────────────────────────────────────────────────────

_ACTIVE_PARAMS: dict = {}


def inject_params(params: dict) -> None:
    """
    Monkey-patch MultiCountryBehavioralModel.get_action_probabilities to use
    the given calibration parameters. Call restore_params() when done.
    """
    global _ACTIVE_PARAMS
    _ACTIVE_PARAMS = dict(params)

    from behavioral_model import MultiCountryBehavioralModel
    MultiCountryBehavioralModel.get_action_probabilities = _patched_get_action_probabilities


def restore_params() -> None:
    """Restore the original get_action_probabilities method."""
    global _ACTIVE_PARAMS
    _ACTIVE_PARAMS = {}

    from behavioral_model import (
        MultiCountryBehavioralModel,
        get_feasible_actions,
        migration_feasibility_score,
    )
    MultiCountryBehavioralModel.get_action_probabilities = _orig_get_action_probabilities


def _orig_get_action_probabilities(self, observation: dict, profile: dict,
                                   country: str = "TUR", agent_state=None) -> dict:
    """
    Reference to the original method logic — preserved here so restore_params()
    has something to put back. This is a clean re-implementation of the
    behavioral_model.py logic using only default constants.
    """
    return _compute_action_probabilities(
        self, observation, profile, country, agent_state, DEFAULT_PARAMS
    )


def _patched_get_action_probabilities(self, observation: dict, profile: dict,
                                      country: str = "TUR", agent_state=None) -> dict:
    """Drop-in replacement that uses _ACTIVE_PARAMS instead of hardcoded values."""
    return _compute_action_probabilities(
        self, observation, profile, country, agent_state, _ACTIVE_PARAMS
    )


def _compute_action_probabilities(model_self, observation: dict, profile: dict,
                                   country: str, agent_state, params: dict) -> dict:
    """
    Core probability computation, fully parameterised.
    Mirrors behavioral_model.py get_action_probabilities logic with calibration
    parameters substituted in place of every hardcoded constant.
    """
    from behavioral_model import get_feasible_actions, migration_feasibility_score

    p = params  # shorthand

    q = observation.get("income_quintile", 3)
    bp = model_self.get_profile(country, q)

    # ── Situational signals ──────────────────────────────────────────────
    fin_gap = observation.get("financial_gap_weekly_tl", 0)
    weekly_inc = max(observation.get("weekly_income_tl", 1), 1)
    fin_pressure_raw = max(0.0, -fin_gap / weekly_inc)
    fin_pressure = fin_pressure_raw * p.get("fin_pressure_scale", 1.0)

    savings_weeks = observation.get("savings_weeks_remaining", 10.0)
    inflation = observation.get("inflation_multiplier", 1.0)
    inflation_shock = max(0.0, inflation - 1.0)

    gov_aid = observation.get("gov_aid_active", False)
    lost_job = observation.get("lost_job", False)
    savings_trend = observation.get("savings_trend", "stable")
    stress = observation.get("stress_level", 0.1)
    tick = observation.get("tick", 1)
    neighbor_protest_pct = observation.get("neighbor_protest_pct", 0.0)
    granovetter_threshold = profile.get("granovetter_threshold", 0.5)

    # ── PROTEST ─────────────────────────────────────────────────────────
    granovetter_met = (
        1.0 if neighbor_protest_pct >= granovetter_threshold
        else (neighbor_protest_pct / max(granovetter_threshold, 0.01)) ** 2
    )
    cascade_protest = (
        bp.protest_propensity
        * granovetter_met
        * (1.0 + stress * 0.5)
        * (1.0 + fin_pressure * 0.4)
        * (1.5 if lost_job else 1.0)
        * (1.0 - bp.institutional_trust * 0.3)
    )

    gate_start = p.get("protest_time_gate_start", 8)
    inf_floor = p.get("protest_inflation_floor", 0.5)
    inflation_gate = min(1.0, max(0.0, (inflation_shock - inf_floor) * 2.5))
    time_gate = min(1.0, max(0.0, (tick - gate_start) / max(gate_start, 1)))
    combined_gate = inflation_gate * time_gate

    spont_base = p.get("spontaneous_protest_base", 0.015)
    stress_wt = p.get("stress_protest_weight", 0.04)
    spontaneous = (
        bp.protest_propensity * (spont_base + stress * stress_wt + fin_pressure * stress_wt)
        if bp.protest_propensity > 0.3
        else bp.protest_propensity * (spont_base * 0.267)  # keep ratio ~0.004/0.015
    ) * combined_gate
    protest_prob = max(spontaneous, cascade_protest)

    # ── PLAN_MIGRATE ────────────────────────────────────────────────────
    sav_thresh = p.get("migration_savings_threshold", 2.0)
    trust_pen = p.get("migration_trust_penalty", 0.6)
    migrate_trigger = (
        1.0 if (savings_weeks < sav_thresh and fin_pressure > 0.5) else
        0.4 if (savings_weeks < sav_thresh * 2 and fin_pressure > 0.3) else
        0.1
    )
    migrate_prob = (
        bp.migration_propensity
        * migrate_trigger
        * (1.0 - bp.institutional_trust * trust_pen)
        * (1.5 if lost_job else 1.0)
        * min(1.5, 1.0 + (tick - 15) / 30.0 if tick > 15 else 0.5)
    )

    # ── COMPLY ──────────────────────────────────────────────────────────
    decay_rate = p.get("comply_decay_rate", 1.0 / 25.0)
    compliance_decay = max(0.0, 1.0 - tick * decay_rate)
    religious_boost = bp.religious_coping * 0.2
    comply_prob = (
        bp.institutional_trust
        * compliance_decay
        * (1.5 if gov_aid else 0.4)
        * (1.0 - fin_pressure * 0.5)
        + religious_boost
    )

    # ── PROTECT_SAVINGS ─────────────────────────────────────────────────
    savings_factor = (
        1.8 if savings_trend == "declining" else
        0.7 if savings_trend == "growing" else 1.0
    )
    protect_prob = (
        bp.savings_consciousness
        * savings_factor
        * (1.0 + inflation_shock * 0.5)
        * (2.0 if savings_weeks < 4 else 0.8 if savings_weeks > 20 else 1.0)
    )

    # ── CUT_* ───────────────────────────────────────────────────────────
    cut_base = fin_pressure * (1.0 + inflation_shock * 0.3)
    food_prot_q12 = p.get("food_protection_q12", 0.4)
    food_protection = bp.food_priority
    if q <= 2:
        cut_food = cut_base * (1.0 - food_protection) * food_prot_q12
        cut_transport = cut_base * 0.40
        cut_other = cut_base * 0.35
    elif q == 3:
        cut_food = cut_base * 0.25
        cut_transport = cut_base * 0.35
        cut_other = cut_base * 0.40
    else:
        cut_food = cut_base * 0.15
        cut_transport = cut_base * 0.30
        cut_other = cut_base * 0.55

    # ── SEEK_EXTRA_INCOME ───────────────────────────────────────────────
    q5_boost = p.get("income_extra_q5_boost", 1.0)
    seek_prob = (
        fin_pressure * 0.35
        * (0.7 if q <= 2 else q5_boost)
        * (1.0 - fin_pressure * 0.2)
    )

    # ── HELP_NEIGHBOR ────────────────────────────────────────────────────
    solidarity_wt = p.get("help_neighbor_solidarity", 0.4)
    help_prob = (
        bp.social_solidarity * solidarity_wt
        * max(0.0, 1.0 - fin_pressure * 1.5)
    )

    # ── ASK_HELP ────────────────────────────────────────────────────────
    ask_prob = (
        bp.financial_distress * 0.25
        * fin_pressure
        * (2.0 if lost_job else 1.0)
    )

    # ── STOCKPILE ───────────────────────────────────────────────────────
    stockpile_prob = (
        inflation_shock * 0.18
        * (1.0 if savings_weeks > 2 else 0.1)
        * (1.5 if inflation > 1.5 else 0.4)
    )

    # ── NO_CHANGE ───────────────────────────────────────────────────────
    no_change_base = p.get("no_change_base", 0.35)
    no_change_prob = max(0.0, no_change_base - fin_pressure * 0.5 - stress * 0.3)

    # Apply migration feasibility
    if agent_state is not None:
        migrate_prob *= migration_feasibility_score(agent_state)

    raw = {
        "PROTEST":           max(0.0, protest_prob),
        "PLAN_MIGRATE":      max(0.0, migrate_prob),
        "COMPLY":            max(0.0, comply_prob),
        "PROTECT_SAVINGS":   max(0.0, protect_prob),
        "CUT_FOOD":          max(0.0, cut_food),
        "CUT_TRANSPORT":     max(0.0, cut_transport),
        "CUT_OTHER":         max(0.0, cut_other),
        "SEEK_EXTRA_INCOME": max(0.0, seek_prob),
        "HELP_NEIGHBOR":     max(0.0, help_prob),
        "ASK_HELP":          max(0.0, ask_prob),
        "STOCKPILE":         max(0.0, stockpile_prob),
        "NO_CHANGE":         max(0.0, no_change_prob),
    }

    if agent_state is not None:
        feasible = get_feasible_actions(agent_state)
        for action in list(raw.keys()):
            if action not in feasible:
                raw[action] = 0.0
        max_cut = getattr(agent_state, "max_food_cut_fraction", 1.0)
        if max_cut < 0.5:
            raw["CUT_FOOD"] = raw["CUT_FOOD"] * max_cut * 2

    total = sum(raw.values())
    if total <= 0:
        return {a: 1 / len(raw) for a in raw}
    return {a: v / total for a, v in raw.items()}


# ─────────────────────────────────────────────────────────────────────────────
# SIMULATION RUNNER (fast WVS mode, no LLM)
# ─────────────────────────────────────────────────────────────────────────────

def _run_single_simulation(params: dict, run_id: str = "cal_run",
                            tmp_dir: str = None, rng_seed: int = 42) -> str:
    """
    Run one WVS simulation with the given params injected.
    Returns the path to the JSONL log file.
    """
    import config
    import simulation as sim_module
    from simulation import Simulation
    from agents import SurveyAgent
    from scenarios.loader import ScenarioLoader

    results_dir = tmp_dir or _RESULTS_DIR

    inject_params(params)
    try:
        orig_seed = config.RANDOM_SEED
        config.RANDOM_SEED = rng_seed

        scenario = ScenarioLoader(_SCENARIO_PATH) if os.path.exists(_SCENARIO_PATH) else None

        _orig_constrained = sim_module.ConstrainedAgent
        _orig_free = sim_module.FreeAgent

        class _SurveyConstrained(SurveyAgent):
            def __init__(self, agent_id, quintile, rng_obj):
                super().__init__(agent_id, quintile, rng_obj,
                                 group="constrained", country="TUR")

        class _SurveyFree(SurveyAgent):
            def __init__(self, agent_id, quintile, rng_obj):
                super().__init__(agent_id, quintile, rng_obj,
                                 group="free", country="TUR")

        sim_module.ConstrainedAgent = _SurveyConstrained
        sim_module.FreeAgent = _SurveyFree

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            sim = Simulation(run_id=run_id, results_dir=results_dir, scenario=scenario)
            summary = sim.run()

        sim_module.ConstrainedAgent = _orig_constrained
        sim_module.FreeAgent = _orig_free
        config.RANDOM_SEED = orig_seed

    finally:
        restore_params()

    return summary["log_path"]


# ─────────────────────────────────────────────────────────────────────────────
# METRICS EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────

def extract_metrics(log_path: str) -> dict:
    """
    Parse a JSONL simulation log and return the five calibration target metrics.

    Returns:
        {
          "first_protest_tick":    int | None,
          "migration_pct":         float,
          "compliance_tick_decay": int | None,
          "q1_food_cut_pct":       float,
          "q5_transport_cut_pct":  float,
        }
    """
    import collections

    records = []
    with open(log_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    agent_actions = [r for r in records if r.get("event") == "agent_action"]

    # ── first_protest_tick: first tick any agent chose PROTEST ──────────
    protest_ticks = [r["tick"] for r in agent_actions if r["action"] == "PROTEST"]
    first_protest = min(protest_ticks) if protest_ticks else None

    # ── migration_pct: % of CONSTRAINED agents who chose PLAN_MIGRATE at least once
    constrained_records = [r for r in agent_actions if r.get("group") == "constrained"]
    all_constrained_ids = set(r["agent_id"] for r in constrained_records)
    migrated_ids = set(r["agent_id"] for r in constrained_records
                       if r["action"] == "PLAN_MIGRATE")
    migration_pct = (
        100.0 * len(migrated_ids) / len(all_constrained_ids)
        if all_constrained_ids else 0.0
    )

    # ── compliance_tick_decay: first tick where constrained COMPLY drops below 20%
    # Count constrained actions per tick, compute COMPLY fraction per tick
    comply_decay_tick = None
    ticks_seen: dict = collections.defaultdict(lambda: {"total": 0, "comply": 0})
    for r in constrained_records:
        t = r["tick"]
        ticks_seen[t]["total"] += 1
        if r["action"] == "COMPLY":
            ticks_seen[t]["comply"] += 1

    for tick in sorted(ticks_seen.keys()):
        data = ticks_seen[tick]
        if data["total"] > 0:
            comply_frac = data["comply"] / data["total"]
            if comply_frac < 0.20:
                comply_decay_tick = tick
                break

    # ── q1_food_cut_pct: % of Q1 constrained ticks where CUT_FOOD was chosen ──
    q1_records = [r for r in constrained_records
                  if r.get("observation", {}).get("income_quintile", 0) == 1]
    q1_food_cut_pct = (
        100.0 * sum(1 for r in q1_records if r["action"] == "CUT_FOOD") / len(q1_records)
        if q1_records else 0.0
    )

    # ── q5_transport_cut_pct: % of Q5 constrained ticks where CUT_TRANSPORT chosen
    q5_records = [r for r in constrained_records
                  if r.get("observation", {}).get("income_quintile", 0) == 5]
    q5_transport_cut_pct = (
        100.0 * sum(1 for r in q5_records if r["action"] == "CUT_TRANSPORT") / len(q5_records)
        if q5_records else 0.0
    )

    return {
        "first_protest_tick":    first_protest,
        "migration_pct":         round(migration_pct, 2),
        "compliance_tick_decay": comply_decay_tick,
        "q1_food_cut_pct":       round(q1_food_cut_pct, 2),
        "q5_transport_cut_pct":  round(q5_transport_cut_pct, 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# FITNESS FUNCTION
# ─────────────────────────────────────────────────────────────────────────────

def compute_fitness(metrics: dict) -> float:
    """
    Lower = better.  Weighted normalised prediction error.
    Metrics outside the acceptable range incur a ×5 penalty.
    Missing metrics (None) are treated as worst-case out-of-range.
    """
    total_fitness = 0.0

    for key, spec in GROUND_TRUTH.items():
        target = spec["target"]
        lo, hi = spec["range"]
        weight = spec["weight"]
        range_size = max(hi - lo, 1)

        value = metrics.get(key)
        if value is None:
            # Treat as maximally wrong: penalise at 5× range_size distance
            total_fitness += weight * 5.0
            continue

        abs_error = abs(value - target)
        normalised = abs_error / range_size

        if value < lo or value > hi:
            normalised *= 5.0  # out-of-range penalty

        total_fitness += weight * normalised

    return total_fitness


# ─────────────────────────────────────────────────────────────────────────────
# GENOME ENCODING / DECODING
# ─────────────────────────────────────────────────────────────────────────────

_PARAM_KEYS = list(PARAM_RANGES.keys())  # fixed ordering


def _clamp_genome(genome: list) -> list:
    """Clamp each gene to its valid range."""
    clamped = []
    for i, key in enumerate(_PARAM_KEYS):
        lo, hi = PARAM_RANGES[key]
        clamped.append(max(lo, min(hi, genome[i])))
    return clamped


def _genome_to_params(genome: list) -> dict:
    return {key: genome[i] for i, key in enumerate(_PARAM_KEYS)}


def _params_to_genome(params: dict) -> list:
    return [params[key] for key in _PARAM_KEYS]


def _random_genome(rng: random.Random) -> list:
    genome = []
    for key in _PARAM_KEYS:
        lo, hi = PARAM_RANGES[key]
        genome.append(rng.uniform(lo, hi))
    return genome


# ─────────────────────────────────────────────────────────────────────────────
# GA OPERATORS
# ─────────────────────────────────────────────────────────────────────────────

def _tournament_select(population: list, fitnesses: list, k: int,
                        rng: random.Random) -> list:
    """Tournament selection. Returns one genome (lower fitness wins)."""
    indices = [rng.randint(0, len(population) - 1) for _ in range(k)]
    best_idx = min(indices, key=lambda i: fitnesses[i])
    return list(population[best_idx])


def _uniform_crossover(parent_a: list, parent_b: list,
                        rng: random.Random, prob: float = 0.5) -> tuple:
    """Uniform crossover with per-gene swap probability."""
    child_a, child_b = [], []
    for ga, gb in zip(parent_a, parent_b):
        if rng.random() < prob:
            child_a.append(gb)
            child_b.append(ga)
        else:
            child_a.append(ga)
            child_b.append(gb)
    return child_a, child_b


def _mutate(genome: list, rng: random.Random, mutation_rate: float = 0.2) -> list:
    """
    Gaussian noise mutation. σ = 10% of the parameter range, applied with
    probability mutation_rate per gene.
    """
    mutated = list(genome)
    for i, key in enumerate(_PARAM_KEYS):
        if rng.random() < mutation_rate:
            lo, hi = PARAM_RANGES[key]
            sigma = (hi - lo) * 0.10
            if _HAS_NUMPY:
                noise = float(_np.random.normal(0, sigma))
            else:
                noise = rng.gauss(0, sigma)
            mutated[i] += noise
    return _clamp_genome(mutated)


# ─────────────────────────────────────────────────────────────────────────────
# EVALUATION HELPER
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_genome(genome: list, tmp_dir: str, run_counter: list,
                    rng_seed: int = 42) -> tuple:
    """
    Run one simulation with this genome's parameters.
    Returns (fitness, metrics_dict).
    """
    params = _genome_to_params(genome)
    run_id = f"cal_{run_counter[0]:04d}"
    run_counter[0] += 1

    try:
        log_path = _run_single_simulation(params, run_id=run_id,
                                          tmp_dir=tmp_dir, rng_seed=rng_seed)
        metrics = extract_metrics(log_path)
        # Clean up log to avoid disk bloat
        try:
            os.remove(log_path)
        except OSError:
            pass
    except Exception as exc:
        # If a simulation fails entirely, assign worst-case fitness
        print(f"  [!] Simulation error ({run_id}): {exc}", file=sys.stderr)
        metrics = {k: None for k in GROUND_TRUTH}

    fitness = compute_fitness(metrics)
    return fitness, metrics


# ─────────────────────────────────────────────────────────────────────────────
# GENETIC ALGORITHM
# ─────────────────────────────────────────────────────────────────────────────

def run_genetic_algorithm(pop_size: int = 20, generations: int = 30,
                           tournament_k: int = 3, crossover_prob: float = 0.5,
                           mutation_rate: float = 0.20, elitism: int = 2,
                           seed: int = 0) -> tuple:
    """
    Run the full GA calibration.

    Returns:
        (best_genome, best_fitness, best_metrics, history)
        where history = list of (generation, best_fitness, best_metrics) tuples.
    """
    rng = random.Random(seed)

    # Ensure tmp directory for logs
    tmp_dir = tempfile.mkdtemp(prefix="sim_cal_")

    # ── Initialise population ──────────────────────────────────────────
    print(f"\nInitialising population ({pop_size} individuals)…")
    population = [_random_genome(rng) for _ in range(pop_size)]

    # Also seed population with default params so we always have a good baseline
    population[0] = _params_to_genome(DEFAULT_PARAMS)

    run_counter = [0]

    # ── Evaluate initial population ────────────────────────────────────
    fitnesses = []
    all_metrics = []
    for idx, genome in enumerate(population):
        print(f"  Evaluating individual {idx + 1}/{pop_size}…", end="\r")
        fit, met = evaluate_genome(genome, tmp_dir, run_counter)
        fitnesses.append(fit)
        all_metrics.append(met)
    print()

    best_idx = fitnesses.index(min(fitnesses))
    best_genome = list(population[best_idx])
    best_fitness = fitnesses[best_idx]
    best_metrics = all_metrics[best_idx]

    history = []

    _print_gen_summary(0, best_fitness, best_metrics, label="Init")

    # ── Generation loop ────────────────────────────────────────────────
    for gen in range(1, generations + 1):
        # Sort by fitness (ascending = better)
        sorted_pairs = sorted(zip(fitnesses, population, all_metrics), key=lambda x: x[0])
        elite_genomes = [list(g) for _, g, _ in sorted_pairs[:elitism]]
        elite_fits = [f for f, _, _ in sorted_pairs[:elitism]]
        elite_metrics = [m for _, _, m in sorted_pairs[:elitism]]

        new_population = elite_genomes[:]
        new_fitnesses = elite_fits[:]
        new_all_metrics = elite_metrics[:]

        # Fill rest of population via selection + crossover + mutation
        while len(new_population) < pop_size:
            parent_a = _tournament_select(population, fitnesses, tournament_k, rng)
            parent_b = _tournament_select(population, fitnesses, tournament_k, rng)
            child_a, child_b = _uniform_crossover(parent_a, parent_b, rng, crossover_prob)
            child_a = _mutate(child_a, rng, mutation_rate)
            child_b = _mutate(child_b, rng, mutation_rate)

            for child in (child_a, child_b):
                if len(new_population) < pop_size:
                    new_population.append(child)
                    # Evaluate deferred (below)
                    new_fitnesses.append(None)
                    new_all_metrics.append(None)

        # Evaluate new (non-elite) individuals
        for idx in range(elitism, len(new_population)):
            fit, met = evaluate_genome(new_population[idx], tmp_dir, run_counter)
            new_fitnesses[idx] = fit
            new_all_metrics[idx] = met

        population = new_population
        fitnesses = new_fitnesses
        all_metrics = new_all_metrics

        gen_best_idx = fitnesses.index(min(fitnesses))
        gen_best_fitness = fitnesses[gen_best_idx]
        gen_best_metrics = all_metrics[gen_best_idx]

        if gen_best_fitness < best_fitness:
            best_fitness = gen_best_fitness
            best_genome = list(population[gen_best_idx])
            best_metrics = gen_best_metrics

        history.append((gen, gen_best_fitness, gen_best_metrics))
        _print_gen_summary(gen, gen_best_fitness, gen_best_metrics,
                            total_gens=generations)

    # Cleanup temp dir
    try:
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)
    except Exception:
        pass

    return best_genome, best_fitness, best_metrics, history


def _print_gen_summary(gen: int, fitness: float, metrics: dict,
                        total_gens: int = None, label: str = None) -> None:
    """Print a compact generation summary line."""
    protest = metrics.get("first_protest_tick")
    migration = metrics.get("migration_pct")
    protest_str = f"protest_tick={protest}" if protest is not None else "protest_tick=None"
    mig_str = f"migration={migration:.0f}%" if migration is not None else "migration=None"

    if label:
        prefix = label
    elif total_gens:
        prefix = f"Gen {gen:>3}/{total_gens}"
    else:
        prefix = f"Gen {gen:>3}"

    print(f"{prefix}: best_fitness={fitness:.4f} ({protest_str}, {mig_str})")


# ─────────────────────────────────────────────────────────────────────────────
# OUTPUT & REPORTING
# ─────────────────────────────────────────────────────────────────────────────

def save_calibrated_params(params: dict, path: str = _CALIBRATED_PATH) -> None:
    """Save best parameters dict to JSON."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(params, fh, indent=2)
    print(f"\nCalibrated params saved → {path}")


def load_calibrated_params(path: str = _CALIBRATED_PATH) -> dict:
    """
    Load previously calibrated parameters from JSON.

    Usage example:
        from calibrate import load_calibrated_params, inject_params, restore_params
        params = load_calibrated_params()
        inject_params(params)
        # ... run your simulation ...
        restore_params()
    """
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def print_comparison(default_metrics: dict, best_metrics: dict) -> None:
    """Print a side-by-side comparison: default vs calibrated vs ground truth."""
    col_w = 22
    print("\n" + "=" * 80)
    print("  CALIBRATION RESULTS: default params vs calibrated params vs ground truth")
    print("=" * 80)
    header = f"  {'Metric':<28} {'Default':>{col_w}} {'Calibrated':>{col_w}} {'Ground Truth':>{col_w}}"
    print(header)
    print("  " + "-" * 76)

    for key, spec in GROUND_TRUTH.items():
        target = spec["target"]
        lo, hi = spec["range"]
        dval = default_metrics.get(key)
        cval = best_metrics.get(key)

        def _fmt(v):
            if v is None:
                return "N/A"
            if isinstance(v, float):
                return f"{v:.1f}"
            return str(v)

        def _flag(v):
            if v is None:
                return " [MISS]"
            return " [OK]" if lo <= v <= hi else " [MISS]"

        print(f"  {key:<28} {_fmt(dval):>{col_w}} {_fmt(cval) + _flag(cval):>{col_w + 7}} "
              f"  {target} [{lo}-{hi}]")

    print("=" * 80)


def print_best_params(params: dict) -> None:
    """Print best params vs defaults, with range for context."""
    print("\n  Best Calibrated Parameters:")
    print(f"  {'Parameter':<32} {'Default':>10} {'Calibrated':>12} {'Range'}")
    print("  " + "-" * 72)
    for key in _PARAM_KEYS:
        lo, hi = PARAM_RANGES[key]
        default_val = DEFAULT_PARAMS.get(key, "—")
        calibrated_val = params.get(key, "—")
        print(f"  {key:<32} {default_val!s:>10} {calibrated_val:>12.4f}  [{lo}, {hi}]")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="GA Calibration — tune behavioral_model.py against Turkey 2023 ground truth"
    )
    parser.add_argument(
        "--quick", action="store_true",
        help="Quick test mode: 5 generations, population 10"
    )
    parser.add_argument(
        "--pop-size", type=int, default=20,
        help="Population size (default: 20)"
    )
    parser.add_argument(
        "--generations", type=int, default=30,
        help="Number of generations (default: 30)"
    )
    parser.add_argument(
        "--seed", type=int, default=0,
        help="Random seed for GA (default: 0)"
    )
    args = parser.parse_args()

    if args.quick:
        pop_size = 10
        generations = 5
        print("[Quick mode] Running 5 generations, population 10")
    else:
        pop_size = args.pop_size
        generations = args.generations

    # Change working directory to script location so imports resolve correctly
    os.chdir(_SCRIPT_DIR)
    if _SCRIPT_DIR not in sys.path:
        sys.path.insert(0, _SCRIPT_DIR)

    # ── Pre-warm the model singleton (loads CSV data once) ────────────
    print("\nLoading survey data (one-time)…")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from behavioral_model import get_model
        get_model()
    print("  Survey data loaded.")

    print(f"\nTarget metrics (Turkey 2023):")
    for key, spec in GROUND_TRUTH.items():
        print(f"  {key:<28} target={spec['target']}  range={spec['range']}  weight={spec['weight']}")

    print(f"\nRunning GA: pop_size={pop_size}, generations={generations}, seed={args.seed}")
    print(f"Total simulations ≈ {pop_size + (pop_size - 2) * generations}")

    # ── Run calibration ───────────────────────────────────────────────
    best_genome, best_fitness, best_metrics, history = run_genetic_algorithm(
        pop_size=pop_size,
        generations=generations,
        seed=args.seed,
    )

    best_params = _genome_to_params(best_genome)

    # ── Run default params to get comparison baseline ─────────────────
    print("\nEvaluating default parameters for comparison…")
    tmp_dir = tempfile.mkdtemp(prefix="sim_default_")
    run_counter = [0]
    default_fit, default_metrics = evaluate_genome(
        _params_to_genome(DEFAULT_PARAMS), tmp_dir, run_counter
    )
    import shutil
    shutil.rmtree(tmp_dir, ignore_errors=True)

    # ── Save results ──────────────────────────────────────────────────
    save_calibrated_params(best_params)

    # ── Print comparison ──────────────────────────────────────────────
    print_comparison(default_metrics, best_metrics)
    print_best_params(best_params)

    print(f"\nDefault fitness:    {default_fit:.4f}")
    print(f"Calibrated fitness: {best_fitness:.4f}")
    improvement = (default_fit - best_fitness) / max(default_fit, 1e-9) * 100
    print(f"Improvement:        {improvement:+.1f}%")

    print(f"\nDone. Calibrated params at: {_CALIBRATED_PATH}")


if __name__ == "__main__":
    main()
