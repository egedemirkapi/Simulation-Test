"""
emotions.py — Per-agent emotional state model for human behavioral simulation.

Grounded in:
  - Appraisal Theory of Emotions (Scherer 2001): emotions arise from cognitive
    appraisal of events along threat, fairness, and expectancy dimensions.
  - Social contagion weights: Kramer et al. 2014 (Facebook emotional contagion
    study) — anger/fear spread faster through networks than hope.
  - Desperation as compound emotion: Van Kleef 2009 (high fear + low hope).

No LLM calls — pure Python state update. Runs inside environment.step().
"""

from dataclasses import dataclass


@dataclass
class EmotionalState:
    fear: float = 0.0         # threat to survival — drives PROTECT_SAVINGS, CUT_*
    anger: float = 0.0        # perceived injustice — drives PROTEST
    hope: float = 0.5         # positive expectancy — drives COMPLY
    desperation: float = 0.0  # compound (high fear + low hope) — drives PLAN_MIGRATE

    def to_dict(self) -> dict:
        return {
            "fear": self.fear,
            "anger": self.anger,
            "hope": self.hope,
            "desperation": self.desperation,
        }


def init_emotional_state(quintile: int, trust: float) -> EmotionalState:
    """
    Initialise emotional state from demographic baseline.
    Q1 (lowest income) starts with higher baseline fear.
    Higher institutional trust maps to higher initial hope.
    """
    base_fear = 0.05 + (5 - quintile) * 0.04   # Q1=0.21, Q5=0.05
    base_hope = min(0.8, trust * 0.65)
    return EmotionalState(
        fear=round(base_fear, 3),
        anger=0.0,
        hope=round(base_hope, 3),
        desperation=round(base_fear * 0.3, 3),
    )


def _avg_emotion(neighbors: list["EmotionalState"]) -> "EmotionalState":
    if not neighbors:
        return EmotionalState(fear=0.0, anger=0.0, hope=0.3, desperation=0.0)
    n = len(neighbors)
    return EmotionalState(
        fear=sum(e.fear for e in neighbors) / n,
        anger=sum(e.anger for e in neighbors) / n,
        hope=sum(e.hope for e in neighbors) / n,
        desperation=sum(e.desperation for e in neighbors) / n,
    )


def update_emotions(
    current: EmotionalState,
    observation: dict,
    neighbor_emotions: list["EmotionalState"],
) -> EmotionalState:
    """
    Update emotional state for one agent for one tick.

    Uses appraisal theory:
      - fear   = threat appraisal (financial + inflation + job loss)
      - anger  = injustice appraisal (hardship + time + social permission)
      - hope   = resource appraisal (aid + savings buffer + trend)
      - desperation = compound (fear × (1 − hope))

    Social contagion (Kramer 2014):
      - anger  spreads at 20% weight (fastest — injustice is viral)
      - fear   spreads at 15% weight
      - hope   spreads at 10% weight (optimism harder to share under crisis)
    """
    avg_nb = _avg_emotion(neighbor_emotions)

    weekly_income = max(observation.get("weekly_income_tl", 1), 1)
    fin_gap = observation.get("financial_gap_weekly_tl", 0)
    financial_pressure = max(0.0, -fin_gap / weekly_income)

    savings_weeks = max(observation.get("savings_weeks_remaining", 10.0), 0.1)
    inflation = observation.get("inflation_multiplier", 1.0)
    inflation_shock = max(0.0, (inflation - 1.0) * 0.22)
    job_loss_hit = 0.18 if observation.get("lost_job") else 0.0
    tick = observation.get("tick", 1)

    # ── FEAR: threat to physical/financial survival ──────────────────────────
    savings_scarcity = min(0.20, (1.0 / savings_weeks) * 0.12)
    fear_signal = min(1.0,
        inflation_shock
        + financial_pressure * 0.32
        + savings_scarcity
        + job_loss_hit
    )
    # momentum: blend current + signal, then contagion
    fear_blended = current.fear * 0.35 + fear_signal * 0.65
    new_fear = min(1.0, fear_blended * 0.85 + avg_nb.fear * 0.15)

    # ── ANGER: injustice + social permission + time-building resentment ──────
    hardship_anger = max(0.0, financial_pressure - 0.12) * 0.38
    social_permission = observation.get("neighbor_protest_pct", 0.0) * 0.32
    time_resentment = (tick / 30.0) * 0.22 * min(1.0, financial_pressure * 2.5)
    anger_signal = min(1.0, hardship_anger + social_permission + time_resentment)
    anger_blended = current.anger * 0.40 + anger_signal * 0.60
    new_anger = min(1.0, anger_blended * 0.80 + avg_nb.anger * 0.20)

    # ── HOPE: resource / outcome expectancy ──────────────────────────────────
    gov_signal = 0.32 if observation.get("gov_aid_active") else 0.0
    buffer_signal = min(0.28, savings_weeks * 0.028)
    trend_signal = 0.18 if observation.get("savings_trend") == "growing" else 0.0
    hope_signal = min(1.0, gov_signal + buffer_signal + trend_signal)
    hope_blended = current.hope * 0.45 + hope_signal * 0.55
    new_hope = max(0.0, min(1.0, hope_blended * 0.90 + avg_nb.hope * 0.10))

    # ── DESPERATION: compound — high fear + low hope ─────────────────────────
    new_desperation = min(1.0, new_fear * 0.58 + (1.0 - new_hope) * 0.42)

    return EmotionalState(
        fear=round(new_fear, 3),
        anger=round(new_anger, 3),
        hope=round(new_hope, 3),
        desperation=round(new_desperation, 3),
    )
