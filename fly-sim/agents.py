

import json
import re
import time
import requests
from typing import Optional

import config
from circuits import CIRCUIT_RULES_TEXT
from environment import VALID_ACTIONS


_ACTION_LIST = ", ".join(sorted(VALID_ACTIONS))

_OUTPUT_FORMAT = (
    "Respond with ONLY the action name and a brief reason, "
    "in this exact format:\nACTION: <action>\nREASON: <one sentence>"
)

_CONSTRAINED_SYSTEM = f"""You are a fruit fly (Drosophila melanogaster) simulated agent.
Your behavior is governed by real neural circuit rules derived from the FlyWire connectome.

{CIRCUIT_RULES_TEXT}

Available actions: {_ACTION_LIST}

{_OUTPUT_FORMAT}
""".strip()

_FREE_SYSTEM = f"""You are a fruit fly in a simple environment.
You can sense food, threats, other flies, and irritants on your body.
Each turn, respond with one action based on what feels natural for a fly.

Available actions: {_ACTION_LIST}

{_OUTPUT_FORMAT}
""".strip()

_BEHAVIORAL_SYSTEM = f"""You are a fruit fly (Drosophila melanogaster) in a simple environment.

Based on published behavioral research, fruit flies are known to:
- Spend roughly 30% of their time grooming — cleaning dust and debris off their body, starting from the head downward.
- Immediately flee from any visible predator, abandoning all other activity without exception.
- Actively seek and consume sugar when hungry. Reject bitter or toxic substances regardless of hunger level.
- Move more directly toward food odors when hunger is high; largely ignore food when satiated.
- Males show territorial aggression near food when competing with other flies. Females tend to avoid other flies.

Each turn, choose the action that best reflects what a real fruit fly would do given your current sensory input.

Available actions: {_ACTION_LIST}

{_OUTPUT_FORMAT}
""".strip()



class BaseAgent:
    def __init__(self, agent_id: str, system_prompt: str):
        self.agent_id = agent_id
        self.system_prompt = system_prompt
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    def query(self, observation: dict) -> tuple[str, str, int, int]:
        """
        Send observation to LLM; return (action, reason, input_tokens, output_tokens).
        Falls back to IDLE on any error.
        """
        user_msg = (
            "Current sensory input:\n"
            + json.dumps(observation, indent=2)
            + "\n\nWhat do you do?"
        )

        payload = {
            "model": config.MODEL,
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {"role": "user",   "content": user_msg},
            ],
            "max_tokens": config.MAX_OUTPUT_TOKENS,
            "temperature": 0.3,
        }

        headers = {
            "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/fly-sim",
            "X-Title": "Fly Connectome Simulation",
        }

        try:
            resp = requests.post(
                config.OPENROUTER_BASE_URL,
                headers=headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()

            content = data["choices"][0]["message"]["content"].strip()
            usage = data.get("usage", {})
            in_tok  = usage.get("prompt_tokens", 0)
            out_tok = usage.get("completion_tokens", 0)

            self.total_input_tokens  += in_tok
            self.total_output_tokens += out_tok

            action, reason = self._parse_response(content)
            return action, reason, in_tok, out_tok

        except Exception as exc:
            return "IDLE", f"API error: {exc}", 0, 0

    

    @staticmethod
    def _parse_response(text: str) -> tuple[str, str]:
        """
        Extract ACTION and REASON from model response.
        Robust to minor formatting variations.
        """
        action = "IDLE"
        reason = text[:120]

        action_match = re.search(r"ACTION\s*:\s*([A-Z_]+)", text, re.IGNORECASE)
        reason_match = re.search(r"REASON\s*:\s*(.+)", text, re.IGNORECASE | re.DOTALL)

        if action_match:
            candidate = action_match.group(1).strip().upper()
            if candidate in VALID_ACTIONS:
                action = candidate

        if reason_match:
            reason = reason_match.group(1).strip()[:200]

        # Fallback: if the model just output a bare action word
        if action == "IDLE":
            for word in text.upper().split():
                clean = re.sub(r"[^A-Z_]", "", word)
                if clean in VALID_ACTIONS:
                    action = clean
                    break

        return action, reason




class ConstrainedAgent(BaseAgent):
    """Agent whose prompt encodes FlyWire circuit-derived behavioral rules."""
    def __init__(self, agent_id: str):
        super().__init__(agent_id, _CONSTRAINED_SYSTEM)
        self.group = "constrained"


class FreeAgent(BaseAgent):
    """Agent with a generic 'you are a fly' prompt — no circuit constraints."""
    def __init__(self, agent_id: str):
        super().__init__(agent_id, _FREE_SYSTEM)
        self.group = "free"


class BehavioralAgent(BaseAgent):
    """Agent with rich literature-derived behavioral knowledge but no connectome circuits."""
    def __init__(self, agent_id: str):
        super().__init__(agent_id, _BEHAVIORAL_SYSTEM)
        self.group = "behavioral"
