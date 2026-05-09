"""
Main simulation loop.

Orchestrates agents + environment for MAX_TICKS ticks,
enforces the $5 budget hard limit, and logs everything.
"""

from typing import Optional

import time
import config
from agents import ConstrainedAgent, FreeAgent, BehavioralAgent, BaseAgent
from environment import Environment
from logger import SimLogger


def _compute_cost(in_tok: int, out_tok: int) -> float:
    return (in_tok * config.COST_PER_INPUT_TOKEN
            + out_tok * config.COST_PER_OUTPUT_TOKEN)


class Simulation:
    def __init__(self, run_id: str = "exp1", results_dir: str = "results"):
        # Build agent roster
        self.agents: list[BaseAgent] = [
            ConstrainedAgent(f"C{i+1}") for i in range(config.NUM_CONSTRAINED)
        ] + [
            FreeAgent(f"F{i+1}") for i in range(config.NUM_FREE)
        ] + [
            BehavioralAgent(f"B{i+1}") for i in range(config.NUM_BEHAVIORAL)
        ]

        self.env = Environment(num_agents=len(self.agents))
        self.logger = SimLogger(run_id, results_dir)
        self.cumulative_cost_usd = 0.0
        self.stopped_early: Optional[str] = None

    # ------------------------------------------------------------------
    # Main run
    # ------------------------------------------------------------------

    def run(self) -> dict:
        print(f"Starting simulation: {config.NUM_CONSTRAINED} constrained + "
              f"{config.NUM_FREE} free + {config.NUM_BEHAVIORAL} behavioral agents, "
              f"max {config.MAX_TICKS} ticks")
        print(f"Log: {self.logger.path}\n")

        for tick in range(1, config.MAX_TICKS + 1):
            self.logger.log_tick_start(tick, self.cumulative_cost_usd)
            print(f"Tick {tick:>3}/{config.MAX_TICKS}  "
                  f"[${self.cumulative_cost_usd:.4f} spent]")

            actions_taken: list[str] = []

            for agent_idx, agent in enumerate(self.agents):
                obs = self.env.get_observation(agent_idx)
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
                )

                actions_taken.append(action)
                print(f"  {agent.agent_id} ({agent.group:>11}): "
                      f"{action:<14}  [{reason[:60]}]")

                # Budget check after every call
                if self.cumulative_cost_usd >= config.BUDGET_USD:
                    self.logger.log_budget_exceeded(self.cumulative_cost_usd)
                    self.stopped_early = f"budget_exceeded at tick {tick}"
                    print(f"\n[!] Budget limit ${config.BUDGET_USD} reached. Stopping.")
                    break

            else:
                # Only step env if we completed the tick without budget breach
                self.env.step(actions_taken)
                continue

            # Budget was exceeded inside inner loop — exit outer loop too
            break

        summary = self._build_summary()
        self.logger.log_run_summary(summary)
        self.logger.close()
        return summary

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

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
