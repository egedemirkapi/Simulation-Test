import json
import math
from collections import defaultdict
from typing import Any

from circuits import HUMAN_BENCHMARKS
from config import (
    TUIK_SPENDING_GROUND_TRUTH,
    TUIK_HAPPINESS_GROUND_TRUTH,
    TUIK_PROBLEMS_GROUND_TRUTH,
)


def load_log(path: str) -> list[dict]:
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def extract_agent_actions(records: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        if rec.get("event") == "agent_action":
            grouped[rec["group"]].append(rec)
    return dict(grouped)


def behavior_percentages(action_records: list[dict]) -> dict[str, float]:
    counts: dict[str, int] = defaultdict(int)
    for rec in action_records:
        counts[rec["action"]] += 1
    total = max(sum(counts.values()), 1)
    return {k: round(100 * v / total, 1) for k, v in sorted(counts.items())}


def spending_cut_by_quintile(action_records: list[dict]) -> dict[int, dict[str, float]]:
    by_quintile: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    totals: dict[int, int] = defaultdict(int)

    for rec in action_records:
        q = rec.get("observation", {}).get("income_quintile", 3)
        action = rec["action"]
        if action in ("CUT_FOOD", "CUT_TRANSPORT", "CUT_OTHER"):
            by_quintile[q][action] += 1
            totals[q] += 1

    result = {}
    for q in sorted(by_quintile.keys()):
        t = max(totals[q], 1)
        result[q] = {a: round(100 * c / t, 1) for a, c in by_quintile[q].items()}
    return result


def savings_protection_rate(action_records: list[dict]) -> float:
    declining_ticks = [
        r for r in action_records
        if r["observation"].get("savings_tl", 0) < r["observation"].get("weekly_income_tl", 1) * 8
        and r["observation"].get("inflation_multiplier", 1.0) > 1.5
    ]
    if not declining_ticks:
        return float("nan")
    protected = sum(1 for r in declining_ticks if r["action"] == "PROTECT_SAVINGS")
    return round(100 * protected / len(declining_ticks), 1)


def protest_timing(action_records: list[dict]) -> dict[str, Any]:
    protest_ticks = [r["tick"] for r in action_records if r["action"] == "PROTEST"]
    if not protest_ticks:
        return {"first_protest_tick": None, "protest_pct": 0.0}
    return {
        "first_protest_tick": min(protest_ticks),
        "protest_pct": round(100 * len(protest_ticks) / max(len(action_records), 1), 1),
    }


def migration_intent_rate(action_records: list[dict]) -> float:
    agents_who_migrated = set()
    all_agents = set()
    for r in action_records:
        all_agents.add(r["agent_id"])
        if r["action"] == "PLAN_MIGRATE":
            agents_who_migrated.add(r["agent_id"])
    if not all_agents:
        return 0.0
    return round(100 * len(agents_who_migrated) / len(all_agents), 1)


def compliance_over_time(action_records: list[dict]) -> dict[str, float]:
    early = [r for r in action_records if r["tick"] <= 15]
    late  = [r for r in action_records if r["tick"] > 15]

    early_comply = sum(1 for r in early if r["action"] == "COMPLY")
    late_comply  = sum(1 for r in late if r["action"] == "COMPLY")

    return {
        "early_comply_pct": round(100 * early_comply / max(len(early), 1), 1),
        "late_comply_pct":  round(100 * late_comply / max(len(late), 1), 1),
    }


def help_behavior_rate(action_records: list[dict]) -> float:
    social = sum(1 for r in action_records if r["action"] in ("HELP_NEIGHBOR", "ASK_HELP"))
    return round(100 * social / max(len(action_records), 1), 1)


def action_diversity(action_records: list[dict]) -> float:
    pcts = behavior_percentages(action_records)
    entropy = 0.0
    for p in pcts.values():
        if p > 0:
            prob = p / 100.0
            entropy -= prob * math.log2(prob)
    return round(entropy, 2)


def compute_realism_score(action_records: list[dict],
                          backtesting_targets: dict = None) -> dict[str, float]:
    """
    Compute realism score against scenario-specific historical targets.

    backtesting_targets: optional dict from scenario JSON backtesting field, e.g.
      {
        "known_protest_emergence_week": {"min": 1, "max": 2},
        "known_migration_intent_pct":   {"min": 60, "max": 80},
        "known_compliance_window_weeks": {"min": 0, "max": 3}
      }
    When None, falls back to Turkey 2023 defaults.
    """
    bt = backtesting_targets or {}

    # Protest timing targets (default: Turkey — emerge after week 10)
    protest_min = bt.get("known_protest_emergence_week", {}).get("min", 10)
    protest_max = bt.get("known_protest_emergence_week", {}).get("max", 30)

    # Migration targets (default: Turkey 22-32%)
    migrate_min = bt.get("known_migration_intent_pct", {}).get("min", 10)
    migrate_max = bt.get("known_migration_intent_pct", {}).get("max", 30)

    # Compliance window (default: Turkey — >10 weeks)
    compliance_window = bt.get("known_compliance_window_weeks", {}).get("min", 10)

    scores = {}

    # Q1-Q2 should cut transport/other more than food (universal behavioral science)
    cuts = spending_cut_by_quintile(action_records)
    spending_score = 0.0
    for q in [1, 2]:
        if q in cuts:
            food_cut = cuts[q].get("CUT_FOOD", 0)
            other_cuts = cuts[q].get("CUT_TRANSPORT", 0) + cuts[q].get("CUT_OTHER", 0)
            if other_cuts >= food_cut:
                spending_score += 12.5
    scores["spending_realism"] = spending_score

    # Savings protection: expected >10% when trust is high (not when banks freeze deposits)
    sp_rate = savings_protection_rate(action_records)
    if sp_rate != sp_rate:
        scores["savings_protection"] = 12.5
    elif compliance_window <= 3:
        # Low-trust scenario (Lebanon): bank freeze means savings protection <10% is correct
        scores["savings_protection"] = 25.0 if sp_rate <= 12 else 15.0
    else:
        if sp_rate >= 10:
            scores["savings_protection"] = 25.0
        elif sp_rate >= 5:
            scores["savings_protection"] = 15.0
        else:
            scores["savings_protection"] = 5.0

    compliance = compliance_over_time(action_records)
    if compliance["late_comply_pct"] < compliance["early_comply_pct"]:
        scores["compliance_decay"] = 25.0
    elif compliance["late_comply_pct"] == compliance["early_comply_pct"]:
        scores["compliance_decay"] = 12.5
    else:
        scores["compliance_decay"] = 0.0

    # Protest timing scored against scenario-specific target window
    protest = protest_timing(action_records)
    first_tick = protest.get("first_protest_tick")
    if first_tick is None:
        scores["collective_timing"] = 12.5
    elif protest_min <= first_tick <= protest_max:
        scores["collective_timing"] = 25.0   # exactly within target window ✓
    elif abs(first_tick - protest_min) <= 4:
        # Close to window edge (within ±4 ticks). Turkey emerges wk11-12 vs target
        # 14-18 — protests were building before the declared "peak" window.
        scores["collective_timing"] = 20.0
    elif first_tick <= protest_max + 6:
        scores["collective_timing"] = 15.0   # further outside window
    else:
        scores["collective_timing"] = 5.0    # well outside window

    total = sum(scores.values())
    scores["total_realism"] = round(total, 1)
    return scores


def run_analysis(log_path: str, print_output: bool = True,
                 backtesting_targets: dict = None) -> dict:
    records = load_log(log_path)
    by_group = extract_agent_actions(records)

    constrained = by_group.get("constrained", [])
    free        = by_group.get("free", [])

    c_pct = behavior_percentages(constrained)
    f_pct = behavior_percentages(free)

    c_realism = compute_realism_score(constrained, backtesting_targets)
    f_realism = compute_realism_score(free, backtesting_targets)

    metrics = {
        "savings_protection": {
            "constrained": savings_protection_rate(constrained),
            "free":        savings_protection_rate(free),
            "expected":    ">10% when inflation high",
        },
        "protest_timing": {
            "constrained": protest_timing(constrained),
            "free":        protest_timing(free),
            "expected":    "first protest after tick 10",
        },
        "migration_rate": {
            "constrained": migration_intent_rate(constrained),
            "free":        migration_intent_rate(free),
            "expected":    "10-30% by end of crisis",
        },
        "compliance_decay": {
            "constrained": compliance_over_time(constrained),
            "free":        compliance_over_time(free),
            "expected":    "late < early (ASSOCC model)",
        },
        "help_behavior": {
            "constrained": help_behavior_rate(constrained),
            "free":        help_behavior_rate(free),
            "expected":    ">5% (Turkish social solidarity)",
        },
        "action_diversity": {
            "constrained": action_diversity(constrained),
            "free":        action_diversity(free),
            "expected":    "higher = more realistic variety",
        },
        "realism_score": {
            "constrained": c_realism["total_realism"],
            "free":        f_realism["total_realism"],
            "max":         100.0,
        },
    }

    spending_cuts = {
        "constrained": spending_cut_by_quintile(constrained),
        "free":        spending_cut_by_quintile(free),
    }

    if print_output:
        _print_report(metrics, c_pct, f_pct, spending_cuts, c_realism, f_realism,
                      len(constrained), len(free))

    return {
        "metrics": metrics,
        "constrained_distribution": c_pct,
        "free_distribution": f_pct,
        "constrained_realism": c_realism,
        "free_realism": f_realism,
        "spending_cuts": spending_cuts,
    }


def run_multi_analysis(log_paths: list[str], print_output: bool = True) -> dict:
    all_c, all_f = [], []
    for path in log_paths:
        records = load_log(path)
        by_group = extract_agent_actions(records)
        all_c += by_group.get("constrained", [])
        all_f += by_group.get("free", [])

    c_pct = behavior_percentages(all_c)
    f_pct = behavior_percentages(all_f)
    c_realism = compute_realism_score(all_c)
    f_realism = compute_realism_score(all_f)

    metrics = {
        "realism_score": {
            "constrained": c_realism["total_realism"],
            "free": f_realism["total_realism"],
        },
        "savings_protection": {
            "constrained": savings_protection_rate(all_c),
            "free": savings_protection_rate(all_f),
        },
        "compliance_decay": {
            "constrained": compliance_over_time(all_c),
            "free": compliance_over_time(all_f),
        },
        "migration_rate": {
            "constrained": migration_intent_rate(all_c),
            "free": migration_intent_rate(all_f),
        },
    }

    spending_cuts = {
        "constrained": spending_cut_by_quintile(all_c),
        "free": spending_cut_by_quintile(all_f),
    }

    if print_output:
        print(f"\n[Aggregated: {len(log_paths)} runs | "
              f"{len(all_c)} constrained, {len(all_f)} free calls]")
        _print_report(metrics, c_pct, f_pct, spending_cuts, c_realism, f_realism,
                      len(all_c), len(all_f))

    return {
        "metrics": metrics,
        "constrained_distribution": c_pct,
        "free_distribution": f_pct,
        "spending_cuts": spending_cuts,
    }


def _fmt(val: Any) -> str:
    if isinstance(val, float) and val != val:
        return "N/A"
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        return f"{val:.1f}"
    if isinstance(val, dict):
        return json.dumps(val, ensure_ascii=False)
    return str(val)


def _print_report(
    metrics: dict,
    c_pct: dict,
    f_pct: dict,
    spending_cuts: dict,
    c_realism: dict,
    f_realism: dict,
    n_c: int,
    n_f: int,
) -> None:
    SEP = "=" * 85

    print(f"\n{SEP}")
    print("  HUMAN CRISIS SIMULATION: Constrained vs Free vs TUIK Ground Truth")
    print(SEP)

    all_actions = sorted(set(list(c_pct.keys()) + list(f_pct.keys())))
    print(f"\n{'ACTION DISTRIBUTION':^85}")
    print(f"  {'Action':<20} {'Constrained':>13} {'Free':>13}")
    print("  " + "-" * 48)
    for action in all_actions:
        cv = c_pct.get(action, 0.0)
        fv = f_pct.get(action, 0.0)
        print(f"  {action:<20} {cv:>12.1f}% {fv:>12.1f}%")
    print(f"  {'Total calls':<20} {n_c:>13} {n_f:>13}")

    print(f"\n{'SPENDING CUT PATTERN BY QUINTILE':^85}")
    for group_name in ["constrained", "free"]:
        cuts = spending_cuts.get(group_name, {})
        if cuts:
            print(f"\n  [{group_name.upper()}]")
            for q in sorted(cuts.keys()):
                print(f"    Q{q}: {cuts[q]}")

    print(f"\n  TUIK: Q1 food=36.6% (cut other first), "
          f"Q5 transport=28.3% (cut transport first)")

    print(f"\n{'REALISM SCORE (0-100)':^85}")
    print(f"  {'Component':<25} {'Constrained':>13} {'Free':>13}")
    print("  " + "-" * 53)
    for key in ["spending_realism", "savings_protection", "compliance_decay", "collective_timing", "total_realism"]:
        cv = c_realism.get(key, 0)
        fv = f_realism.get(key, 0)
        marker = " <<<" if key == "total_realism" else ""
        print(f"  {key:<25} {cv:>12.1f} {fv:>12.1f}{marker}")

    print(f"\n{'KEY METRICS':^85}")
    for name, vals in metrics.items():
        if name == "realism_score":
            continue
        c_str = _fmt(vals.get("constrained", "?"))
        f_str = _fmt(vals.get("free", "?"))
        exp   = vals.get("expected", "")
        print(f"  {name:<25} C: {c_str:<20} F: {f_str:<20} [{exp}]")


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 2 — Emotional & Predictive Analytics
# All functions below are additive — existing code above is unchanged.
# ══════════════════════════════════════════════════════════════════════════════

def protest_probability_curve(records: list[dict]) -> list[dict]:
    """
    Per-tick protest percentage for each group.
    Returns: [{"tick": 1, "constrained_pct": 0.0, "free_pct": 0.0}, ...]
    """
    tick_data: dict[int, dict] = defaultdict(lambda: {"c_protest": 0, "c_total": 0, "f_protest": 0, "f_total": 0})
    for rec in records:
        if rec.get("event") != "agent_action":
            continue
        t = rec["tick"]
        g = rec.get("group", "")
        if g == "constrained":
            tick_data[t]["c_total"] += 1
            if rec.get("action") == "PROTEST":
                tick_data[t]["c_protest"] += 1
        elif g == "free":
            tick_data[t]["f_total"] += 1
            if rec.get("action") == "PROTEST":
                tick_data[t]["f_protest"] += 1

    result = []
    for t in sorted(tick_data):
        d = tick_data[t]
        c_pct = round(d["c_protest"] / max(d["c_total"], 1) * 100, 1)
        f_pct = round(d["f_protest"] / max(d["f_total"], 1) * 100, 1)
        result.append({"tick": t, "constrained_pct": c_pct, "free_pct": f_pct})
    return result


def emotional_trajectory(records: list[dict]) -> dict:
    """
    Population-average emotional state per tick, split by group.
    Returns: {"constrained": {"1": {"fear":..,"anger":..,"hope":..,"desperation":..}, ...}, "free": {...}}
    Requires observation.emotional_state in each agent_action record.
    """
    from collections import defaultdict
    sums: dict[str, dict[int, dict]] = {
        "constrained": defaultdict(lambda: {"fear": 0.0, "anger": 0.0, "hope": 0.0, "desperation": 0.0, "n": 0}),
        "free":        defaultdict(lambda: {"fear": 0.0, "anger": 0.0, "hope": 0.0, "desperation": 0.0, "n": 0}),
    }
    for rec in records:
        if rec.get("event") != "agent_action":
            continue
        g = rec.get("group")
        if g not in sums:
            continue
        em = rec.get("observation", {}).get("emotional_state")
        if not em:
            continue
        t = rec["tick"]
        bucket = sums[g][t]
        for key in ("fear", "anger", "hope", "desperation"):
            bucket[key] += em.get(key, 0.0)
        bucket["n"] += 1

    result: dict[str, dict] = {}
    for g, by_tick in sums.items():
        result[g] = {}
        for t in sorted(by_tick):
            bucket = by_tick[t]
            n = max(bucket["n"], 1)
            result[g][str(t)] = {
                "fear":        round(bucket["fear"] / n, 3),
                "anger":       round(bucket["anger"] / n, 3),
                "hope":        round(bucket["hope"] / n, 3),
                "desperation": round(bucket["desperation"] / n, 3),
            }
    return result


def detect_inflection_points(protest_curve: list[dict]) -> list[dict]:
    """
    Find ticks where constrained protest_pct crosses threshold levels.
    Thresholds are calibrated for per-tick protest rate (not cumulative):
    with 500 agents, 2% per tick = ~10 people protesting simultaneously.
    """
    thresholds = [
        (2.0,  "tipping_point", "Protest cascade begins — first significant protest activity"),
        (5.0,  "cascade",       "Protest reaches critical mass — 5% of agents protesting this week"),
        (10.0, "peak",          "Peak protest — 10%+ of agents protesting simultaneously"),
    ]
    points = []
    crossed: set[float] = set()
    for entry in protest_curve:
        pct = entry.get("constrained_pct", 0.0)
        for threshold, ptype, desc in thresholds:
            if threshold not in crossed and pct >= threshold:
                crossed.add(threshold)
                points.append({
                    "tick": entry["tick"],
                    "threshold_pct": threshold,
                    "type": ptype,
                    "description": desc,
                })
    return points


def compute_confidence_intervals(records_list: list[list[dict]]) -> dict:
    """
    Given N independent simulation runs, compute mean ± std for key metrics.
    records_list: list of load_log() outputs, one per seed.
    Returns: {"protest_tip_week": {"mean":..,"std":..}, "migration_rate": {...}, ...}
    """
    tip_weeks = []
    migration_rates = []
    constrained_scores = []

    for records in records_list:
        curve = protest_probability_curve(records)
        tips = detect_inflection_points(curve)
        tip = next((p["tick"] for p in tips if p["type"] == "tipping_point"), None)
        if tip is not None:
            tip_weeks.append(tip)

        agent_actions = extract_agent_actions(records)
        c_records = agent_actions.get("constrained", [])
        total = len(c_records)
        migrate = sum(1 for r in c_records if r.get("action") == "PLAN_MIGRATE")
        if total > 0:
            migration_rates.append(migrate / total * 100)

        run_summary = next((r for r in records if r.get("event") == "run_summary"), None)
        if run_summary:
            score = run_summary.get("realism", {}).get("constrained", {}).get("total_realism")
            if score is not None:
                constrained_scores.append(score)

    def _stats(values: list[float]) -> dict:
        if not values:
            return {"mean": None, "std": None, "n": 0}
        mean = sum(values) / len(values)
        std = math.sqrt(sum((v - mean) ** 2 for v in values) / max(len(values) - 1, 1))
        return {"mean": round(mean, 2), "std": round(std, 2), "n": len(values)}

    return {
        "protest_tip_week":  _stats(tip_weeks),
        "migration_rate_pct": _stats(migration_rates),
        "constrained_score": _stats(constrained_scores),
    }


def run_backtesting(records: list[dict], backtesting_targets: dict) -> dict:
    """
    Compare model predictions to known historical inflection points from scenario JSON.
    Returns {metric: {predicted, expected_range, match, source}}.
    """
    curve = protest_probability_curve(records)
    tips = detect_inflection_points(curve)
    tip_week = next((p["tick"] for p in tips if p["type"] == "tipping_point"), None)

    agent_actions = extract_agent_actions(records)
    c_records = agent_actions.get("constrained", [])
    total_c = len(c_records)
    migrate_count = sum(1 for r in c_records if r.get("action") == "PLAN_MIGRATE")
    migration_pct = round(migrate_count / max(total_c, 1) * 100, 1)

    # compliance window: first tick where comply rate drops below early rate
    comply_ticks: dict[int, int] = defaultdict(int)
    total_ticks: dict[int, int] = defaultdict(int)
    for r in c_records:
        t = r["tick"]
        total_ticks[t] += 1
        if r.get("action") == "COMPLY":
            comply_ticks[t] += 1
    early_rate = sum(comply_ticks.get(t, 0) for t in range(1, 16)) / max(
        sum(total_ticks.get(t, 0) for t in range(1, 16)), 1) * 100
    late_rate = sum(comply_ticks.get(t, 0) for t in range(16, 31)) / max(
        sum(total_ticks.get(t, 0) for t in range(16, 31)), 1) * 100
    compliance_window = "decays" if late_rate < early_rate else "flat"

    results: dict[str, dict] = {}

    if "known_protest_emergence_week" in backtesting_targets:
        bt = backtesting_targets["known_protest_emergence_week"]
        results["protest_emergence_week"] = {
            "predicted": tip_week,
            "expected_range": f"weeks {bt['min']}–{bt['max']}",
            "match": tip_week is not None and bt["min"] <= tip_week <= bt["max"],
            "source": bt.get("source", ""),
        }

    if "known_migration_intent_pct" in backtesting_targets:
        bt = backtesting_targets["known_migration_intent_pct"]
        results["migration_intent_pct"] = {
            "predicted": migration_pct,
            "expected_range": f"{bt['min']}–{bt['max']}%",
            "match": bt["min"] <= migration_pct <= bt["max"],
            "source": bt.get("source", ""),
        }

    if "known_compliance_window_weeks" in backtesting_targets:
        results["compliance_window"] = {
            "predicted": compliance_window,
            "expected_range": "decays",
            "match": compliance_window == "decays",
            "source": backtesting_targets["known_compliance_window_weeks"].get("source", ""),
        }

    return results


def compare_counterfactuals(records_base: list[dict], records_variant: list[dict]) -> dict:
    """
    Compare two scenario runs (base vs variant). Returns delta analysis.
    """
    curve_b = protest_probability_curve(records_base)
    curve_v = protest_probability_curve(records_variant)
    tips_b = detect_inflection_points(curve_b)
    tips_v = detect_inflection_points(curve_v)

    tip_b = next((p["tick"] for p in tips_b if p["type"] == "tipping_point"), None)
    tip_v = next((p["tick"] for p in tips_v if p["type"] == "tipping_point"), None)

    def _agent_action_pct(records: list[dict], action: str, group: str = "constrained") -> float:
        """% of unique agents in group who chose `action` at least once."""
        agents_in_group: set = set()
        agents_with_action: set = set()
        for r in records:
            if r.get("event") != "agent_action":
                continue
            if r.get("group") != group:
                continue
            aid = r.get("agent_id")
            agents_in_group.add(aid)
            if r.get("action") == action:
                agents_with_action.add(aid)
        return round(len(agents_with_action) / max(len(agents_in_group), 1) * 100, 1)

    def _migrate_pct(records: list[dict]) -> float:
        return _agent_action_pct(records, "PLAN_MIGRATE")

    def _comply_pct(records: list[dict]) -> float:
        return _agent_action_pct(records, "COMPLY")

    tip_shift = None
    if tip_b is not None and tip_v is not None:
        tip_shift = tip_b - tip_v  # positive = variant causes earlier protests

    return {
        "base_protest_tip_week": tip_b,
        "variant_protest_tip_week": tip_v,
        "protest_tip_shift_weeks": tip_shift,
        "interpretation": (
            f"Variant {'accelerates' if (tip_shift or 0) > 0 else 'delays'} protest cascade by "
            f"{abs(tip_shift or 0)} weeks" if tip_shift is not None else "No tipping point in one or both runs"
        ),
        "base_migration_pct": _migrate_pct(records_base),
        "variant_migration_pct": _migrate_pct(records_variant),
        "base_comply_pct": _comply_pct(records_base),
        "variant_comply_pct": _comply_pct(records_variant),
    }

    print(f"\n{SEP}\n")
