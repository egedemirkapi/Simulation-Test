import random
from typing import Optional

import config
from agents import ConstrainedAgent, FreeAgent
from environment import Environment
from logger import SimLogger


def _compute_cost(in_tok: int, out_tok: int) -> float:
    return (in_tok * config.COST_PER_INPUT_TOKEN
            + out_tok * config.COST_PER_OUTPUT_TOKEN)


class Simulation:
    def __init__(self, run_id: str = "exp1", results_dir: str = "results",
                 scenario=None):
        self.rng = random.Random(config.RANDOM_SEED)

        total_agents = config.NUM_CONSTRAINED + config.NUM_FREE
        self.env = Environment(num_agents=total_agents, seed=config.RANDOM_SEED,
                               scenario=scenario)

        quintile_list = [self.env.agents[i].quintile for i in range(total_agents)]

        self.agents = []
        for i in range(config.NUM_CONSTRAINED):
            q = quintile_list[i]
            self.agents.append(ConstrainedAgent(f"C{i+1}", q, self.rng))

        for i in range(config.NUM_FREE):
            idx = config.NUM_CONSTRAINED + i
            q = quintile_list[idx]
            self.agents.append(FreeAgent(f"F{i+1}", q, self.rng))

        # Refine emotional state baselines now that real trust values are known
        self.env.link_profiles(self.agents)

        self.logger = SimLogger(run_id, results_dir)
        self.cumulative_cost_usd = 0.0
        self.stopped_early: Optional[str] = None

    def run(self) -> dict:
        print(f"Starting: {config.NUM_CONSTRAINED} constrained + "
              f"{config.NUM_FREE} free, {config.MAX_TICKS} ticks")
        print(f"Model: {config.MODEL} | Budget: ${config.BUDGET_USD}")
        print(f"Log: {self.logger.path}\n")

        for tick in range(1, config.MAX_TICKS + 1):
            self.logger.log_tick_start(tick, self.cumulative_cost_usd)

            event = config.CRISIS_EVENTS.get(tick, "")
            if event:
                print(f"\n  >>> HAFTA {tick}: {event[:80]}...")
            print(f"Tick {tick:>3}/{config.MAX_TICKS}  "
                  f"[${self.cumulative_cost_usd:.4f}]  "
                  f"inflation={self.env.inflation:.1f}x  "
                  f"unemp={self.env.unemployment_rate:.0%}")

            actions_taken: list[str] = []
            obs_snapshots: list[dict] = []

            for agent_idx, agent in enumerate(self.agents):
                obs = self.env.get_observation(agent_idx)
                obs_snapshots.append(obs)
                action, reason, in_tok, out_tok = agent.query(obs)
                tick_cost = _compute_cost(in_tok, out_tok)
                self.cumulative_cost_usd += tick_cost

                self.logger.log_agent_action(
                    tick=tick,
                    agent_id=agent.agent_id,
                    group=agent.group,
                    observation=obs,
                    action=action,
                    reason=reason,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    tick_cost_usd=tick_cost,
                    profile=agent.profile,
                )

                actions_taken.append(action)
                print(f"  {agent.agent_id} ({agent.group:>11}) Q{agent.profile.get('income_quintile','?')}: "
                      f"{action:<18}  [{reason[:55]}]")

                if self.cumulative_cost_usd >= config.BUDGET_USD:
                    self.logger.log_budget_exceeded(self.cumulative_cost_usd)
                    self.stopped_early = f"budget_exceeded at tick {tick}"
                    print(f"\n[!] Budget limit ${config.BUDGET_USD} reached.")
                    break

            else:
                self.env.step(actions_taken, obs_snapshots)
                continue

            break

        summary = self._build_summary()
        self.logger.log_run_summary(summary)
        self.logger.close()
        return summary

    def _build_summary(self) -> dict:
        total_in  = sum(a.total_input_tokens  for a in self.agents)
        total_out = sum(a.total_output_tokens for a in self.agents)
        return {
            "ticks_completed": self.env.tick,
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_cost_usd": round(self.cumulative_cost_usd, 6),
            "stopped_early": self.stopped_early,
            "log_path": self.logger.path,
        }
