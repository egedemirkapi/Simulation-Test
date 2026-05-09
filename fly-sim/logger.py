"""
JSON logger — records every agent action every tick.
"""

import json
import os
from datetime import datetime


class SimLogger:
    def __init__(self, run_id: str, results_dir: str = "results"):
        os.makedirs(results_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = os.path.join(results_dir, f"run_{run_id}_{ts}.jsonl")
        self._file = open(self.path, "w", encoding="utf-8")
        self.records: list[dict] = []

    def log(self, record: dict) -> None:
        self._file.write(json.dumps(record) + "\n")
        self._file.flush()
        self.records.append(record)

    def log_tick_start(self, tick: int, cumulative_cost_usd: float) -> None:
        self.log({
            "event": "tick_start",
            "tick": tick,
            "cumulative_cost_usd": round(cumulative_cost_usd, 6),
        })

    def log_agent_action(
        self,
        tick: int,
        agent_id: str,
        group: str,
        observation: dict,
        action: str,
        reason: str,
        input_tokens: int,
        output_tokens: int,
        tick_cost_usd: float,
    ) -> None:
        self.log({
            "event": "agent_action",
            "tick": tick,
            "agent_id": agent_id,
            "group": group,
            "observation": observation,
            "action": action,
            "reason": reason,
            "tokens": {
                "input": input_tokens,
                "output": output_tokens,
            },
            "tick_cost_usd": round(tick_cost_usd, 6),
        })

    def log_budget_exceeded(self, cumulative_cost_usd: float) -> None:
        self.log({
            "event": "budget_exceeded",
            "cumulative_cost_usd": round(cumulative_cost_usd, 6),
        })

    def log_run_summary(self, summary: dict) -> None:
        self.log({"event": "run_summary", **summary})

    def close(self) -> None:
        self._file.close()
