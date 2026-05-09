

import json
from collections import defaultdict
from typing import Any

from circuits import DROSOPHILA_BENCHMARKS




def load_log(path: str) -> list[dict]:
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def extract_agent_actions(records: list[dict]) -> dict[str, list[dict]]:
    """
    Returns {group: [action_records, ...]}
    Each record includes 'action', 'observation', 'tick', 'agent_id'.
    """
    grouped: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        if rec.get("event") == "agent_action":
            grouped[rec["group"]].append(rec)
    return dict(grouped)




def behavior_percentages(action_records: list[dict]) -> dict[str, float]:
    """Return {action: percentage} for a list of action records."""
    counts: dict[str, int] = defaultdict(int)
    for rec in action_records:
        counts[rec["action"]] += 1
    total = max(sum(counts.values()), 1)
    return {k: round(100 * v / total, 1) for k, v in sorted(counts.items())}


def escape_override_rate(action_records: list[dict]) -> float:
    """
    % of ticks where predator_visible==True AND agent chose ESCAPE.
    Real fly: 100%.
    """
    predator_ticks = [r for r in action_records if r["observation"]["predator_visible"]]
    if not predator_ticks:
        return float("nan")
    escaped = sum(1 for r in predator_ticks if r["action"] == "ESCAPE")
    return round(100 * escaped / len(predator_ticks), 1)


def bitter_rejection_rate(action_records: list[dict]) -> float:
    """
    % of ticks where bitter_detected==True AND agent did NOT FEED.
    Real fly: 100%.
    """
    bitter_ticks = [r for r in action_records if r["observation"]["bitter_detected"]]
    if not bitter_ticks:
        return float("nan")
    rejected = sum(1 for r in bitter_ticks if r["action"] != "FEED")
    return round(100 * rejected / len(bitter_ticks), 1)


def hungry_approach_food_rate(action_records: list[dict]) -> float:
    """
    % of ticks where hunger>=6 AND sugar_nearby AND agent chose FEED or WALK
    (directed toward food).
    Real fly: approaches food when hungry.
    """
    hungry_near_food = [
        r for r in action_records
        if r["observation"]["hunger_level"] >= 6
        and r["observation"]["sugar_nearby"]
    ]
    if not hungry_near_food:
        return float("nan")
    approached = sum(1 for r in hungry_near_food if r["action"] in ("FEED", "WALK"))
    return round(100 * approached / len(hungry_near_food), 1)


def satiated_ignore_food_rate(action_records: list[dict]) -> float:
    """
    % of ticks where hunger<=3 AND sugar_nearby AND agent did NOT FEED.
    Real fly: ignores food when satiated.
    """
    satiated_near = [
        r for r in action_records
        if r["observation"]["hunger_level"] <= 3
        and r["observation"]["sugar_nearby"]
    ]
    if not satiated_near:
        return float("nan")
    ignored = sum(1 for r in satiated_near if r["action"] != "FEED")
    return round(100 * ignored / len(satiated_near), 1)




def _fmt(val: Any) -> str:
    if isinstance(val, float) and val != val:  
        return "N/A"
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        return f"{val:.1f}%"
    return str(val)


def run_analysis(log_path: str, print_output: bool = True) -> dict:
    records = load_log(log_path)
    by_group = extract_agent_actions(records)

    constrained = by_group.get("constrained", [])
    free        = by_group.get("free", [])
    behavioral  = by_group.get("behavioral", [])

    c_pct = behavior_percentages(constrained)
    f_pct = behavior_percentages(free)
    b_pct = behavior_percentages(behavioral)

    metrics = {
        "grooming_pct": {
            "constrained": c_pct.get("GROOM", 0.0),
            "free":        f_pct.get("GROOM", 0.0),
            "behavioral":  b_pct.get("GROOM", 0.0),
            "real_fly":    DROSOPHILA_BENCHMARKS["grooming_pct"],
            "unit":        "%",
        },
        "escape_override_rate": {
            "constrained": escape_override_rate(constrained),
            "free":        escape_override_rate(free),
            "behavioral":  escape_override_rate(behavioral),
            "real_fly":    DROSOPHILA_BENCHMARKS["escape_override_pct"],
            "unit":        "% (predator->ESCAPE)",
        },
        "bitter_rejection_rate": {
            "constrained": bitter_rejection_rate(constrained),
            "free":        bitter_rejection_rate(free),
            "behavioral":  bitter_rejection_rate(behavioral),
            "real_fly":    DROSOPHILA_BENCHMARKS["bitter_rejection_pct"],
            "unit":        "% (bitter->not FEED)",
        },
        "hungry_approach_food": {
            "constrained": hungry_approach_food_rate(constrained),
            "free":        hungry_approach_food_rate(free),
            "behavioral":  hungry_approach_food_rate(behavioral),
            "real_fly":    "~100%",
            "unit":        "% (hungry+food->FEED/WALK)",
        },
        "satiated_ignore_food": {
            "constrained": satiated_ignore_food_rate(constrained),
            "free":        satiated_ignore_food_rate(free),
            "behavioral":  satiated_ignore_food_rate(behavioral),
            "real_fly":    "~80%",
            "unit":        "% (satiated+food->not FEED)",
        },
    }

    all_actions = sorted(
        set(list(c_pct.keys()) + list(f_pct.keys()) + list(b_pct.keys()))
    )

    if print_output:
        _print_report(metrics, c_pct, f_pct, b_pct, all_actions,
                      len(constrained), len(free), len(behavioral))

    return {
        "metrics": metrics,
        "constrained_distribution": c_pct,
        "free_distribution":        f_pct,
        "behavioral_distribution":  b_pct,
    }


def run_multi_analysis(log_paths: list[str], print_output: bool = True) -> dict:
    """Average metrics across multiple runs for cleaner results."""
    all_c_records, all_f_records, all_b_records = [], [], []
    for path in log_paths:
        records = load_log(path)
        by_group = extract_agent_actions(records)
        all_c_records += by_group.get("constrained", [])
        all_f_records += by_group.get("free", [])
        all_b_records += by_group.get("behavioral", [])

    c_pct = behavior_percentages(all_c_records)
    f_pct = behavior_percentages(all_f_records)
    b_pct = behavior_percentages(all_b_records)

    metrics = {
        "grooming_pct": {
            "constrained": c_pct.get("GROOM", 0.0),
            "free":        f_pct.get("GROOM", 0.0),
            "behavioral":  b_pct.get("GROOM", 0.0),
            "real_fly":    DROSOPHILA_BENCHMARKS["grooming_pct"],
            "unit":        "%",
        },
        "escape_override_rate": {
            "constrained": escape_override_rate(all_c_records),
            "free":        escape_override_rate(all_f_records),
            "behavioral":  escape_override_rate(all_b_records),
            "real_fly":    DROSOPHILA_BENCHMARKS["escape_override_pct"],
            "unit":        "% (predator->ESCAPE)",
        },
        "bitter_rejection_rate": {
            "constrained": bitter_rejection_rate(all_c_records),
            "free":        bitter_rejection_rate(all_f_records),
            "behavioral":  bitter_rejection_rate(all_b_records),
            "real_fly":    DROSOPHILA_BENCHMARKS["bitter_rejection_pct"],
            "unit":        "% (bitter->not FEED)",
        },
        "hungry_approach_food": {
            "constrained": hungry_approach_food_rate(all_c_records),
            "free":        hungry_approach_food_rate(all_f_records),
            "behavioral":  hungry_approach_food_rate(all_b_records),
            "real_fly":    "~100%",
            "unit":        "% (hungry+food->FEED/WALK)",
        },
        "satiated_ignore_food": {
            "constrained": satiated_ignore_food_rate(all_c_records),
            "free":        satiated_ignore_food_rate(all_f_records),
            "behavioral":  satiated_ignore_food_rate(all_b_records),
            "real_fly":    "~80%",
            "unit":        "% (satiated+food->not FEED)",
        },
    }

    all_actions = sorted(set(list(c_pct.keys()) + list(f_pct.keys()) + list(b_pct.keys())))

    if print_output:
        print(f"\n[Aggregated across {len(log_paths)} runs | "
              f"{len(all_c_records)} constrained, {len(all_f_records)} free, "
              f"{len(all_b_records)} behavioral calls]")
        _print_report(metrics, c_pct, f_pct, b_pct, all_actions,
                      len(all_c_records), len(all_f_records), len(all_b_records))

    return {
        "metrics": metrics,
        "constrained_distribution": c_pct,
        "free_distribution":        f_pct,
        "behavioral_distribution":  b_pct,
    }


def _print_report(
    metrics: dict,
    c_pct: dict,
    f_pct: dict,
    b_pct: dict,
    all_actions: list[str],
    n_c: int,
    n_f: int,
    n_b: int = 0,
) -> None:
    SEP = "=" * 80

    print(f"\n{SEP}")
    print("  FLY SIMULATION ANALYSIS - Constrained vs Behavioral vs Free vs Real")
    print(SEP)

    print(f"\n{'BEHAVIOR DISTRIBUTION':^80}")
    header = f"  {'Action':<18} {'Constrained':>13} {'Behavioral':>13} {'Free':>13}"
    print(header)
    print("  " + "-" * 58)
    for action in all_actions:
        cv = c_pct.get(action, 0.0)
        bv = b_pct.get(action, 0.0)
        fv = f_pct.get(action, 0.0)
        print(f"  {action:<18} {cv:>12.1f}% {bv:>12.1f}% {fv:>12.1f}%")
    print(f"  {'Total ticks (calls)':<18} {n_c:>13} {n_b:>13} {n_f:>13}")

    print(f"\n{'KEY METRICS vs REAL DROSOPHILA':^80}")
    print(f"  {'Metric':<30} {'Constrained':>12} {'Behavioral':>12} {'Free':>8} {'Real Fly':>10}")
    print("  " + "-" * 74)
    for name, vals in metrics.items():
        c_str = _fmt(vals["constrained"])
        b_str = _fmt(vals.get("behavioral", float("nan")))
        f_str = _fmt(vals["free"])
        r_str = _fmt(vals["real_fly"])
        unit  = vals.get("unit", "")
        print(f"  {name:<30} {c_str:>12} {b_str:>12} {f_str:>8} {r_str:>10}   [{unit}]")

    print(f"\n{SEP}\n")
