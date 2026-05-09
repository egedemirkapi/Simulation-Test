import argparse
import os
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())


def smoke_test():
    print("=== SMOKE TEST (offline) ===\n")

    from environment import Environment, VALID_ACTIONS
    from logger import SimLogger
    import config

    num_agents = 4
    env = Environment(num_agents=num_agents)
    logger = SimLogger("smoke", "results")

    print(f"Agents: {num_agents}")
    print(f"Actions: {sorted(VALID_ACTIONS)}")
    print(f"Inflation: {env.inflation}x | Unemployment: {env.unemployment_rate:.0%}\n")

    for i in range(min(2, num_agents)):
        obs = env.get_observation(i)
        print(f"Agent {i}:")
        for k, v in obs.items():
            print(f"  {k}: {v}")
        print()

    actions = ["NO_CHANGE", "CUT_FOOD", "PROTECT_SAVINGS", "COMPLY"][:num_agents]
    for i, action in enumerate(actions):
        obs = env.get_observation(i)
        logger.log_agent_action(
            tick=1,
            agent_id=f"T{i+1}",
            group="constrained" if i < 2 else "free",
            observation=obs,
            action=action,
            reason="smoke test",
            input_tokens=100,
            output_tokens=20,
            tick_cost_usd=0.0001,
        )

    env.step(actions)
    print(f"Stepped. Inflation: {env.inflation}x")

    for i in range(min(2, num_agents)):
        agent = env.agents[i]
        print(f"Agent {i}: savings={agent.savings_tl:.0f} TL, "
              f"stress={agent.stress:.2f}, action={agent.last_action}")

    logger.log_run_summary({"ticks_completed": 1, "note": "smoke_test"})
    logger.close()

    print(f"\nLog: {logger.path}")

    from analysis import run_analysis
    print("\nAnalysis:\n")
    run_analysis(logger.path, print_output=True)
    print("PASSED.\n")


def preview_profiles():
    import random
    import config
    from agents import generate_profile

    rng = random.Random(config.RANDOM_SEED)
    print("=== PROFILES ===\n")

    for q in range(1, 6):
        p = generate_profile(f"Preview_Q{q}", q, rng)
        print(f"--- Q{q} ---")
        for k, v in p.items():
            if k == "ocean":
                print(f"  {k}:")
                for trait, val in v.items():
                    print(f"    {trait}: {val}")
            else:
                print(f"  {k}: {v}")
        print()


def run_wvs(scenario_path: str = None, run_id: str = "wvs1",
            country: str = "TUR") -> str:
    """
    Run simulation using multi-country survey-grounded agents.
    No LLM, no API key, runs in seconds.
    country: TUR (Turkey), NGA (Nigeria), ARG (Argentina), EGY (Egypt)
    """
    from simulation import Simulation
    from analysis import run_analysis
    from agents import SurveyAgent
    from behavioral_model import get_model

    # Print loaded country summary
    model = get_model()
    model.print_country_summary()

    scenario_loader = None
    if scenario_path:
        from scenarios.loader import ScenarioLoader
        scenario_loader = ScenarioLoader(scenario_path)
        print(f"Scenario: {scenario_loader.name} | Country profile: {country}")

    import simulation as sim_module
    _orig_constrained = sim_module.ConstrainedAgent
    _orig_free = sim_module.FreeAgent

    class _SurveyConstrained(SurveyAgent):
        def __init__(self, agent_id, quintile, rng):
            super().__init__(agent_id, quintile, rng,
                             group="constrained", country=country)

    class _SurveyFree(SurveyAgent):
        def __init__(self, agent_id, quintile, rng):
            super().__init__(agent_id, quintile, rng,
                             group="free", country=country)

    sim_module.ConstrainedAgent = _SurveyConstrained
    sim_module.FreeAgent = _SurveyFree

    sim = Simulation(run_id=run_id, results_dir="results", scenario=scenario_loader)
    summary = sim.run()

    sim_module.ConstrainedAgent = _orig_constrained
    sim_module.FreeAgent = _orig_free

    print("\n--- Survey-Grounded Summary ---")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print("\n--- Analysis ---")
    bt_targets = scenario_loader.backtesting if scenario_loader else None
    run_analysis(summary["log_path"], print_output=True, backtesting_targets=bt_targets)
    return summary["log_path"]


def run_wvs_compare(scenario_path: str, variant: str, country: str = "TUR",
                    run_id_base: str = "wvs_base", run_id_var: str = "wvs_variant") -> tuple:
    """
    Run base + variant with survey-grounded agents and export counterfactual diff.
    No API key needed. Both runs complete in seconds.
    """
    print(f"\n=== WVS COUNTERFACTUAL: base vs {variant} (country={country}) ===\n")

    base_log = run_wvs(scenario_path=scenario_path, run_id=run_id_base, country=country)
    var_log  = _run_wvs_with_variant(scenario_path=scenario_path, variant=variant,
                                     run_id=run_id_var, country=country)

    from scenarios.loader import ScenarioLoader
    sc = ScenarioLoader(scenario_path)

    from export_demo_data import export
    out_path = os.path.join("results", "simulation-data-compare.json")
    export(
        log_path=base_log,
        out_path=out_path,
        variant_log_path=var_log,
        backtesting_targets=sc.backtesting,
        scenario_name=sc.name,
        variant_name=variant,
    )
    print(f"\nCounterfactual export: {out_path}")
    return base_log, var_log


def _run_wvs_with_variant(scenario_path: str, variant: str, run_id: str,
                           country: str) -> str:
    """Internal: run WVS simulation with a scenario variant applied."""
    from simulation import Simulation
    from agents import SurveyAgent
    from scenarios.loader import ScenarioLoader

    scenario_loader = ScenarioLoader(scenario_path).apply_variant(variant)
    print(f"[Variant] {scenario_loader.name}")

    import simulation as sim_module
    _orig_c = sim_module.ConstrainedAgent
    _orig_f = sim_module.FreeAgent

    class _SurveyConstrained(SurveyAgent):
        def __init__(self, agent_id, quintile, rng):
            super().__init__(agent_id, quintile, rng, group="constrained", country=country)

    class _SurveyFree(SurveyAgent):
        def __init__(self, agent_id, quintile, rng):
            super().__init__(agent_id, quintile, rng, group="free", country=country)

    sim_module.ConstrainedAgent = _SurveyConstrained
    sim_module.FreeAgent = _SurveyFree

    sim = Simulation(run_id=run_id, results_dir="results", scenario=scenario_loader)
    summary = sim.run()

    sim_module.ConstrainedAgent = _orig_c
    sim_module.FreeAgent = _orig_f

    return summary["log_path"]


def run_experiment(run_id: str = "exp1", scenario_path: str = None,
                   variant: str = None) -> str:
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        print("ERROR: OPENROUTER_API_KEY not set.")
        print("Add to .env:  OPENROUTER_API_KEY=sk-or-your-key-here")
        sys.exit(1)

    from simulation import Simulation
    from analysis import run_analysis

    scenario_loader = None
    if scenario_path:
        from scenarios.loader import ScenarioLoader
        scenario_loader = ScenarioLoader(scenario_path)
        if variant:
            scenario_loader = scenario_loader.apply_variant(variant)
        print(f"Scenario: {scenario_loader.name}")

    sim = Simulation(run_id=run_id, results_dir="results", scenario=scenario_loader)
    summary = sim.run()

    print("\n--- Summary ---")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    print("\n--- Analysis ---")
    run_analysis(summary["log_path"], print_output=True)
    return summary["log_path"]


def run_multiple(n: int):
    from analysis import run_multi_analysis
    log_paths = []
    for i in range(1, n + 1):
        print(f"\n{'='*60}")
        print(f"  RUN {i}/{n}")
        print(f"{'='*60}")
        path = run_experiment(run_id=f"multi{i}")
        log_paths.append(path)

    print(f"\n{'='*60}")
    print(f"  AGGREGATED ({n} runs)")
    print(f"{'='*60}")
    run_multi_analysis(log_paths, print_output=True)


def analyze_only(log_path: str):
    from analysis import run_analysis
    if not os.path.exists(log_path):
        print(f"ERROR: {log_path} not found")
        sys.exit(1)
    run_analysis(log_path, print_output=True)


def analyze_all_results():
    from analysis import run_multi_analysis
    import glob
    logs = sorted(glob.glob("results/run_exp*.jsonl") + glob.glob("results/run_multi*.jsonl"))
    if not logs:
        print("No logs found in results/")
        sys.exit(1)
    print(f"Found {len(logs)} logs")
    run_multi_analysis(logs, print_output=True)


def _scenario_path(name: str) -> str:
    """Resolve scenario name → JSON path relative to scenarios/ folder."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenarios")
    # Accept name with or without .json extension
    if not name.endswith(".json"):
        name = name + ".json"
    path = os.path.join(base, name)
    if not os.path.exists(path):
        print(f"ERROR: Scenario not found: {path}")
        print(f"Available: {', '.join(os.listdir(base))}")
        sys.exit(1)
    return path


def run_compare(scenario_path: str, variant: str, run_id_base: str = "exp_base",
                run_id_var: str = "exp_variant"):
    """Run base + variant scenario and export with counterfactual diff."""
    print(f"\n=== COUNTERFACTUAL COMPARISON: base vs {variant} ===\n")

    base_log = run_experiment(run_id=run_id_base, scenario_path=scenario_path)
    var_log  = run_experiment(run_id=run_id_var,  scenario_path=scenario_path, variant=variant)

    from scenarios.loader import ScenarioLoader
    sc = ScenarioLoader(scenario_path)

    from export_demo_data import export
    out_path = os.path.join("results", "simulation-data-compare.json")
    export(
        log_path=base_log,
        out_path=out_path,
        variant_log_path=var_log,
        backtesting_targets=sc.backtesting,
        scenario_name=sc.name,
        variant_name=variant,
    )
    print(f"\nCounterfactual export: {out_path}")
    return base_log, var_log


def run_backtest(scenario_path: str, seeds: list[int] = None):
    """Run N seeds and report confidence intervals + backtesting."""
    import glob as _glob
    if seeds is None:
        seeds = [42, 43, 44]

    print(f"\n=== BACKTESTING: {len(seeds)} seeds ===\n")
    from scenarios.loader import ScenarioLoader
    sc = ScenarioLoader(scenario_path)

    log_paths = []
    for seed in seeds:
        import config
        orig_seed = config.RANDOM_SEED
        config.RANDOM_SEED = seed
        log = run_experiment(run_id=f"bt_seed{seed}", scenario_path=scenario_path)
        log_paths.append(log)
        config.RANDOM_SEED = orig_seed

    from analysis import load_log, compute_confidence_intervals, run_backtesting
    records_list = [load_log(p) for p in log_paths]
    ci = compute_confidence_intervals(records_list)
    bt = run_backtesting(records_list[0], sc.backtesting)

    print("\n=== CONFIDENCE INTERVALS ===")
    for metric, stats in ci.items():
        print(f"  {metric:<25} mean={stats['mean']}  std={stats['std']}  n={stats['n']}")

    print("\n=== BACKTESTING vs HISTORICAL ===")
    for metric, result in bt.items():
        status = "MATCH" if result.get("match") else "MISS"
        print(f"  {metric:<30} predicted={result.get('predicted')}  "
              f"expected={result.get('expected_range')}  [{status}]")
        if result.get("source"):
            print(f"    source: {result['source']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Human Crisis Simulation — Phase 2")
    parser.add_argument("--test",        action="store_true", help="Offline smoke test")
    parser.add_argument("--profiles",    action="store_true", help="Preview agent profiles")
    parser.add_argument("--analyze",     metavar="LOGFILE",   help="Analyze a specific log")
    parser.add_argument("--analyze-all", action="store_true", help="Analyze all logs")
    parser.add_argument("--runs",        type=int, default=1, help="Number of runs")
    parser.add_argument("--scenario",    metavar="NAME",      help="Scenario name (e.g. turkey_economic_crisis)")
    parser.add_argument("--variant",     metavar="NAME",      help="Variant modifier (e.g. no_aid, early_aid)")
    parser.add_argument("--compare",     metavar="VARIANT",   help="Run base + variant and export counterfactual")
    parser.add_argument("--backtest",    action="store_true", help="Run 3 seeds + backtesting report")
    parser.add_argument("--wvs",         action="store_true", help="Run survey-grounded simulation (no LLM, instant)")
    parser.add_argument("--country",     metavar="CODE",      help="Country profile: TUR, NGA, ARG, EGY (default: TUR)", default="TUR")
    args = parser.parse_args()

    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    sc_path = _scenario_path(args.scenario) if args.scenario else None

    if args.wvs and args.compare:
        if not sc_path:
            sc_path = _scenario_path("turkey_economic_crisis")
        run_wvs_compare(sc_path, args.compare, country=args.country)
    elif args.wvs:
        run_wvs(scenario_path=sc_path, country=args.country)
    elif args.test:
        smoke_test()
    elif args.profiles:
        preview_profiles()
    elif args.analyze:
        analyze_only(args.analyze)
    elif args.analyze_all:
        analyze_all_results()
    elif args.compare:
        if not sc_path:
            sc_path = _scenario_path("turkey_economic_crisis")
        run_compare(sc_path, args.compare)
    elif args.backtest:
        if not sc_path:
            sc_path = _scenario_path("turkey_economic_crisis")
        run_backtest(sc_path)
    elif args.runs > 1:
        run_multiple(args.runs)
    else:
        run_experiment(scenario_path=sc_path, variant=args.variant)
