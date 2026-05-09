"""
Entry point for the fly connectome simulation experiment.

Usage:
    python run.py                     # full experiment
    python run.py --test              # single-tick smoke test (no API calls)
    python run.py --analyze <logfile> # re-run analysis on existing log
"""

import argparse
import os
import sys

# Load .env file if present (KEY=VALUE lines, no external deps needed)
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

# ---------------------------------------------------------------------------
# Quick offline smoke-test (no API key needed)
# ---------------------------------------------------------------------------

def smoke_test() -> None:
    """
    Instantiates all components, runs one fake tick, verifies log is written.
    No LLM calls — uses IDLE as a placeholder action.
    """
    print("=== SMOKE TEST (offline) ===\n")

    from environment import Environment, VALID_ACTIONS
    from logger import SimLogger
    import config

    env = Environment(num_agents=2)
    logger = SimLogger("smoke", "results")

    obs0 = env.get_observation(0)
    obs1 = env.get_observation(1)

    print("Agent 0 observation:", obs0)
    print("Agent 1 observation:", obs1)

    logger.log_agent_action(
        tick=1, agent_id="C1", group="constrained",
        observation=obs0, action="IDLE", reason="smoke test",
        input_tokens=10, output_tokens=5,
        tick_cost_usd=0.0001,
    )
    logger.log_agent_action(
        tick=1, agent_id="F1", group="free",
        observation=obs1, action="WALK", reason="smoke test",
        input_tokens=10, output_tokens=5,
        tick_cost_usd=0.0001,
    )
    env.step(["IDLE", "WALK"])

    obs0_t2 = env.get_observation(0)
    print("\nAgent 0 observation after step:", obs0_t2)

    logger.log_run_summary({"ticks_completed": 1, "note": "smoke_test"})
    logger.close()

    print(f"\nLog written to: {logger.path}")
    print("\nSmoke test PASSED.\n")


# ---------------------------------------------------------------------------
# Full experiment
# ---------------------------------------------------------------------------

def run_experiment(run_id: str = "exp1") -> str:
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        print("ERROR: OPENROUTER_API_KEY environment variable is not set.")
        print("Add to .env:  OPENROUTER_API_KEY=sk-or-your-key-here")
        sys.exit(1)

    from simulation import Simulation
    from analysis import run_analysis

    sim = Simulation(run_id=run_id, results_dir="results")
    summary = sim.run()

    print("\n--- Run Summary ---")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    print("\n--- Analysis ---")
    run_analysis(summary["log_path"], print_output=True)
    return summary["log_path"]


def run_multiple(n: int) -> None:
    from analysis import run_multi_analysis
    log_paths = []
    for i in range(1, n + 1):
        print(f"\n{'='*60}")
        print(f"  RUN {i} of {n}")
        print(f"{'='*60}")
        path = run_experiment(run_id=f"multi{i}")
        log_paths.append(path)

    print(f"\n{'='*60}")
    print(f"  AGGREGATED RESULTS ({n} runs)")
    print(f"{'='*60}")
    run_multi_analysis(log_paths, print_output=True)


# ---------------------------------------------------------------------------
# Standalone analysis
# ---------------------------------------------------------------------------

def analyze_only(log_path: str) -> None:
    from analysis import run_analysis
    if not os.path.exists(log_path):
        print(f"ERROR: log file not found: {log_path}")
        sys.exit(1)
    run_analysis(log_path, print_output=True)


def analyze_all_results() -> None:
    from analysis import run_multi_analysis
    import glob
    logs = sorted(glob.glob("results/run_exp*.jsonl"))
    if not logs:
        print("No experiment logs found in results/")
        sys.exit(1)
    print(f"Found {len(logs)} logs: {[os.path.basename(l) for l in logs]}")
    run_multi_analysis(logs, print_output=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fly connectome simulation")
    parser.add_argument("--test",        action="store_true", help="Run offline smoke test")
    parser.add_argument("--analyze",     metavar="LOGFILE",   help="Analyze single log")
    parser.add_argument("--analyze-all", action="store_true", help="Aggregate all exp logs")
    parser.add_argument("--runs",        type=int, default=1, help="Number of runs (default: 1)")
    args = parser.parse_args()

    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    if args.test:
        smoke_test()
    elif args.analyze:
        analyze_only(args.analyze)
    elif args.analyze_all:
        analyze_all_results()
    elif args.runs > 1:
        run_multiple(args.runs)
    else:
        run_experiment()
