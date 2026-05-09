"""
Agent Cognition Layer
----------------------
Adds three missing human behavioral mechanisms on top of the survey model:

1. MEMORY       — agents track what they did and whether it worked
2. BELIEF UPDATE — Bayesian trust revision based on government action
3. NETWORK CASCADE — information spreads through social network, not just %

These are grounded in:
  - Reinforcement learning / habit formation (Wood & Neal 2007)
  - Bayesian belief updating (Epstein 2014 agent-based social simulation)
  - Social influence theory (Watts 2002 small world contagion)
  - ASSOCC compliance decay (Dignum et al. 2020)
"""

from dataclasses import dataclass, field
from collections import deque


# ─────────────────────────────────────────────────────────────────────────────
# 1. AGENT MEMORY
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ActionMemory:
    """
    Tracks recent action history and whether each action improved the
    agent's situation. Drives habit formation and strategy adaptation.

    Memory window: 4 ticks (one month of weekly decisions).
    """
    history: deque = field(default_factory=lambda: deque(maxlen=4))
    # action → cumulative outcome score (-1 bad, 0 neutral, +1 good)
    outcome_scores: dict = field(default_factory=dict)

    def record(self, action: str, savings_delta: float, stress_delta: float):
        """
        Record what was done and whether it helped.
        Good outcome: savings increased OR stress decreased.
        Bad outcome: savings fell AND stress rose.
        """
        outcome = 0.0
        if savings_delta > 0:
            outcome += 0.5
        elif savings_delta < -500:
            outcome -= 0.5
        if stress_delta < -0.02:
            outcome += 0.3
        elif stress_delta > 0.05:
            outcome -= 0.3

        self.history.append((action, outcome))
        prev = self.outcome_scores.get(action, 0.0)
        # Exponential moving average — recent outcomes weighted more
        self.outcome_scores[action] = prev * 0.6 + outcome * 0.4

    def get_action_modifier(self, action: str) -> float:
        """
        Returns a multiplier (0.5 - 2.0) for this action's probability.
        Actions that worked get boosted. Actions that failed get penalized.
        """
        score = self.outcome_scores.get(action, 0.0)
        # Map [-1, +1] → [0.5, 2.0]
        return 1.0 + score * 0.8

    def last_action(self) -> str:
        if self.history:
            return self.history[-1][0]
        return "NO_CHANGE"

    def repeated_failure(self, action: str, n: int = 2) -> bool:
        """True if action was tried n times recently with bad outcomes."""
        recent = [(a, o) for a, o in self.history if a == action]
        return len(recent) >= n and all(o < -0.1 for _, o in recent[-n:])


def apply_memory_to_probs(probs: dict, memory: ActionMemory) -> dict:
    """
    Modulate action probabilities using the agent's learned outcomes.
    Implements habit formation: reinforced actions become more likely.
    """
    if not memory.outcome_scores:
        return probs  # No history yet

    adjusted = {}
    for action, prob in probs.items():
        modifier = memory.get_action_modifier(action)
        # If this action repeatedly failed, strongly penalize
        if memory.repeated_failure(action):
            modifier *= 0.3
        adjusted[action] = max(0.0, prob * modifier)

    total = sum(adjusted.values())
    if total <= 0:
        return probs
    return {a: v / total for a, v in adjusted.items()}


# ─────────────────────────────────────────────────────────────────────────────
# 2. BAYESIAN BELIEF UPDATING
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class BeliefState:
    """
    Agent's belief about government trustworthiness, updated each tick.
    Uses simplified Bayesian updating: prior × likelihood → posterior.

    Starts from WVS institutional_trust baseline (survey-grounded).
    """
    trust: float = 0.5          # P(government will help)
    aid_promised: bool = False  # did gov signal aid was coming?
    aid_delivered: bool = False # did aid actually arrive?
    ticks_since_promise: int = 0
    update_count: int = 0

    def update(self, gov_aid_active: bool, gov_aid_amount: float,
               inflation: float, tick: int):
        """
        Update trust based on what the government did vs. what was expected.
        """
        # Evidence: government delivered aid
        if gov_aid_active and gov_aid_amount > 0:
            if self.aid_promised:
                # Aid was promised AND delivered → strong trust boost
                likelihood_ratio = 3.0
            else:
                # Aid came unexpectedly → moderate boost
                likelihood_ratio = 1.8
            self.aid_delivered = True
        elif self.aid_promised and not gov_aid_active and self.ticks_since_promise > 3:
            # Government promised aid but didn't deliver → trust collapse
            likelihood_ratio = 0.3
        elif inflation > 2.5 and not gov_aid_active:
            # High inflation, no help → slow trust erosion
            likelihood_ratio = 0.8
        else:
            likelihood_ratio = 1.0  # no new evidence

        # Bayesian update: new_trust ∝ prior × likelihood
        posterior = (self.trust * likelihood_ratio) / (
            self.trust * likelihood_ratio + (1 - self.trust)
        )
        # Dampen extreme values — people rarely hit 0 or 1 trust
        self.trust = max(0.05, min(0.95, posterior))

        # Track aid promise signals
        if gov_aid_active:
            self.aid_promised = True
            self.ticks_since_promise = 0
        elif self.aid_promised:
            self.ticks_since_promise += 1
            if self.ticks_since_promise > 8:
                # Aid ended too long ago — reset promise state
                self.aid_promised = False
                self.aid_delivered = False

        self.update_count += 1


def get_trust_from_belief(belief: BeliefState) -> float:
    """Returns current trust level to use in action probability computation."""
    return belief.trust


# ─────────────────────────────────────────────────────────────────────────────
# 3. NETWORK INFORMATION CASCADE
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class NetworkSignal:
    """
    Information that propagates through the social network.
    More specific than a raw neighbor_protest_pct number.
    """
    # What neighbors are actually communicating
    protest_signal: float = 0.0      # weighted protest exposure
    migration_signal: float = 0.0    # migration intent spreading
    distress_signal: float = 0.0     # economic hardship signals
    hope_signal: float = 0.0         # positive signals (aid, recovery)
    panic_signal: float = 0.0        # stockpiling / fear contagion


def compute_network_signal(observation: dict,
                            neighbor_emotions: list = None) -> NetworkSignal:
    """
    Builds a richer social influence signal from the observation.
    Implements Watts (2002) contagion: signal strength depends on
    exposure intensity, not just binary neighbor count.

    Anger spreads faster than hope (Kramer et al. 2014 Facebook study).
    """
    neighbor_actions = observation.get("neighbor_actions", {})
    n_neighbors = max(sum(neighbor_actions.values()), 1)

    # Protest signal — amplified by anger contagion (Kramer 2014: 20% spread)
    protest_n = neighbor_actions.get("PROTEST", 0)
    protest_raw = protest_n / n_neighbors

    # Migration signal — spreads at 15% contagion (lower than protest)
    migrate_n = neighbor_actions.get("PLAN_MIGRATE", 0)
    migration_raw = migrate_n / n_neighbors

    # Distress signal — CUT_* + ASK_HELP signals economic hardship in network
    distress_n = (neighbor_actions.get("CUT_FOOD", 0)
                  + neighbor_actions.get("ASK_HELP", 0)
                  + neighbor_actions.get("CUT_TRANSPORT", 0))
    distress_raw = distress_n / n_neighbors

    # Hope signal — COMPLY + HELP_NEIGHBOR signal stability
    hope_n = (neighbor_actions.get("COMPLY", 0)
              + neighbor_actions.get("HELP_NEIGHBOR", 0))
    hope_raw = hope_n / n_neighbors

    # Panic signal — STOCKPILE spreads fear of shortage
    panic_n = neighbor_actions.get("STOCKPILE", 0)
    panic_raw = panic_n / n_neighbors

    # Apply contagion weights from Kramer et al. 2014
    # Anger/protest: 20% social contagion
    # Fear/distress: 15%
    # Hope: 10% (slower positive contagion)
    em_anger = em_fear = em_hope = 0.0
    if neighbor_emotions:
        valid = [e for e in neighbor_emotions if hasattr(e, 'anger')]
        if valid:
            em_anger = sum(e.anger for e in valid) / len(valid)
            em_fear = sum(e.fear for e in valid) / len(valid)
            em_hope = sum(e.hope for e in valid) / len(valid)

    return NetworkSignal(
        protest_signal=min(1.0, protest_raw * 0.80 + em_anger * 0.20),
        migration_signal=min(1.0, migration_raw * 0.85 + em_fear * 0.15),
        distress_signal=min(1.0, distress_raw * 0.85 + em_fear * 0.15),
        hope_signal=min(1.0, hope_raw * 0.90 + em_hope * 0.10),
        panic_signal=min(1.0, panic_raw * 0.85 + em_fear * 0.15),
    )


def apply_network_to_probs(probs: dict, signal: NetworkSignal,
                            granovetter_threshold: float) -> dict:
    """
    Adjust action probabilities based on what the social network is signaling.

    Granovetter (1978): collective action emerges when network exposure
    crosses individual threshold — not before, sharply after.
    """
    adjusted = dict(probs)

    # PROTEST cascade — Granovetter threshold model
    if signal.protest_signal >= granovetter_threshold:
        # Threshold crossed → sharp protest amplification
        cascade_factor = 1.0 + (signal.protest_signal - granovetter_threshold) * 3.0
        adjusted["PROTEST"] = min(0.6, adjusted.get("PROTEST", 0) * cascade_factor)
    else:
        # Below threshold — protest slightly suppressed (social proof of non-action)
        adjusted["PROTEST"] = adjusted.get("PROTEST", 0) * 0.7

    # PLAN_MIGRATE — seeing neighbors leave makes it more thinkable
    adjusted["PLAN_MIGRATE"] = min(0.4,
        adjusted.get("PLAN_MIGRATE", 0) * (1.0 + signal.migration_signal * 1.5)
    )

    # STOCKPILE — panic buying is highly contagious
    adjusted["STOCKPILE"] = min(0.3,
        adjusted.get("STOCKPILE", 0) * (1.0 + signal.panic_signal * 2.0)
    )

    # COMPLY — seeing neighbors comply reinforces compliance (social proof)
    adjusted["COMPLY"] = min(0.5,
        adjusted.get("COMPLY", 0) * (1.0 + signal.hope_signal * 0.8)
    )

    # Normalize
    total = sum(adjusted.values())
    if total <= 0:
        return probs
    return {a: v / total for a, v in adjusted.items()}
