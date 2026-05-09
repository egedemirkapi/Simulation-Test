import math
import random
from config import (
    RANDOM_SEED, NUM_CONSTRAINED, NUM_FREE, MAX_TICKS,
    INCOME_QUINTILES, CRISIS_EVENTS,
    TUIK_SPENDING_GROUND_TRUTH,
)
from emotions import EmotionalState, init_emotional_state, update_emotions

VALID_ACTIONS = {
    "CUT_FOOD",
    "CUT_TRANSPORT",
    "CUT_OTHER",
    "PROTECT_SAVINGS",
    "SEEK_EXTRA_INCOME",
    "HELP_NEIGHBOR",
    "ASK_HELP",
    "PROTEST",
    "PLAN_MIGRATE",
    "COMPLY",
    "STOCKPILE",
    "NO_CHANGE",
}


class AgentState:
    def __init__(self, agent_id: str, quintile: int, rng: random.Random):
        q = INCOME_QUINTILES[quintile]
        self.agent_id = agent_id
        self.quintile = quintile
        self.monthly_income_tl = q["monthly_income_tl"]

        savings_months = rng.uniform(0, quintile * 1.2)
        self.savings_tl = self.monthly_income_tl * savings_months

        avg = TUIK_SPENDING_GROUND_TRUTH["average"]
        self.spending_pct = {
            "food": avg["food"] + rng.uniform(-3, 3),
            "housing": avg["housing"] + rng.uniform(-2, 2),
            "transport": avg["transport"] + rng.uniform(-3, 3),
            "other": avg["other"] + rng.uniform(-3, 3),
        }

        self.stress = rng.uniform(0.05, 0.15)
        self.neighbors: list[int] = []
        self.last_action = "NO_CHANGE"
        self.crisis_exposure = 0.0
        self.migration_intent = False
        self.lost_job = False
        # Emotional state — initialised with default trust; refined after profiles linked
        self.emotional_state: EmotionalState = init_emotional_state(quintile, 0.5)
        # Household composition — overwritten in link_profiles()
        self.household_size: int = 1
        self.n_children: int = 0
        self.n_elderly: int = 0
        self.has_health_condition: bool = False
        self.housing: str = "own"
        self.monthly_rent_tl: float = 0.0
        self.food_floor_weekly_tl: float = 500.0
        self.age: int = 35
        self.education: str = "secondary"
        self.location: str = "urban"
        self.employment: str = "employed_formal"

    @property
    def food_spend_weekly_tl(self) -> float:
        return (self.monthly_income_tl * self.spending_pct["food"] / 100.0) / 4.33

    @property
    def max_food_cut_fraction(self) -> float:
        """How much food spending can be cut before hitting caloric floor (0-1)."""
        above_floor = self.food_spend_weekly_tl - self.food_floor_weekly_tl
        return max(0.0, above_floor / max(self.food_spend_weekly_tl, 1.0))

    @property
    def monthly_expenses_tl(self) -> float:
        total_pct = sum(self.spending_pct.values())
        return self.monthly_income_tl * (total_pct / 100.0)

    @property
    def net_monthly_tl(self) -> float:
        return self.monthly_income_tl - self.monthly_expenses_tl


class Environment:
    def __init__(self, num_agents: int, seed: int = RANDOM_SEED, scenario=None):
        self.rng = random.Random(seed)
        self.num_agents = num_agents
        self.tick = 0
        self._scenario = scenario  # optional ScenarioLoader

        self.inflation = 1.0
        self.unemployment_rate = 0.10
        self.gov_aid_active = False
        self.gov_aid_amount_tl = 0

        self.agents: list[AgentState] = []
        quintile_assignments = self._assign_quintiles(num_agents)
        for i in range(num_agents):
            q = quintile_assignments[i]
            self.agents.append(AgentState(f"A{i+1}", q, self.rng))

        self._build_social_network()

        self.protest_count = 0
        self.migration_count = 0
        self.help_count = 0

    def _assign_quintiles(self, n: int) -> list[int]:
        """Assign quintiles ensuring each half (constrained/free) is balanced."""
        half = n // 2
        first_half = self._balanced_quintiles(half)
        second_half = self._balanced_quintiles(n - half)
        return first_half + second_half

    def _balanced_quintiles(self, n: int) -> list[int]:
        per_q = n // 5
        remainder = n % 5
        quintiles = []
        for q in range(1, 6):
            count = per_q + (1 if q <= remainder else 0)
            quintiles.extend([q] * count)
        self.rng.shuffle(quintiles)
        return quintiles

    def link_profiles(self, agents: list) -> None:
        """
        Refine emotional state and copy household fields from agent profiles.
        Called from Simulation after agents are created with generate_profile().
        """
        for i, env_agent in enumerate(self.agents):
            if i < len(agents):
                p = agents[i].profile
                trust = p.get("institutional_trust", 0.5)
                env_agent.emotional_state = init_emotional_state(env_agent.quintile, trust)
                env_agent.household_size = p.get("household_size", 1)
                env_agent.n_children = p.get("n_children", 0)
                env_agent.n_elderly = p.get("n_elderly", 0)
                env_agent.has_health_condition = p.get("has_health_condition", False)
                env_agent.housing = p.get("housing", "own")
                env_agent.monthly_rent_tl = p.get("monthly_rent_tl", 0.0)
                env_agent.food_floor_weekly_tl = p.get("food_floor_weekly_tl", 500.0)
                env_agent.age = p.get("age", 35)
                env_agent.education = p.get("education", "secondary")
                env_agent.location = p.get("location", "urban")
                env_agent.employment = p.get("employment", "employed_formal")

    def _avg_neighbor_emotions(self, agent_index: int) -> list:
        """Return list of EmotionalState objects for all neighbours."""
        agent = self.agents[agent_index]
        return [self.agents[n].emotional_state for n in agent.neighbors]

    def _build_social_network(self):
        for i, agent in enumerate(self.agents):
            n_neighbors = self.rng.randint(3, min(8, self.num_agents - 1))
            candidates = [j for j in range(self.num_agents) if j != i]
            agent.neighbors = self.rng.sample(candidates, n_neighbors)

    def step(self, agent_actions: list[str], obs_snapshots: list[dict] = None) -> None:
        """
        obs_snapshots: list of observation dicts collected BEFORE this step
        (passed in from simulation.py so we can feed them to emotion update).
        """
        self.tick += 1
        self._apply_crisis_event()

        self.protest_count = 0
        self.migration_count = 0
        self.help_count = 0

        for i, action in enumerate(agent_actions):
            action = action.upper().strip()
            agent = self.agents[i]
            agent.last_action = action

            if action == "CUT_FOOD":
                # Quantitative: cut by actual available headroom above caloric floor
                from behavioral_model import food_cut_amount
                cut_frac = food_cut_amount(agent)
                if cut_frac > 0.001:
                    current_pct = agent.spending_pct["food"]
                    new_pct = current_pct * (1.0 - cut_frac)
                    # Hard floor: (food_floor_weekly * 4.33 / monthly_income) * 100
                    floor_pct = (agent.food_floor_weekly_tl * 4.33
                                 / max(agent.monthly_income_tl, 1)) * 100
                    agent.spending_pct["food"] = max(floor_pct, new_pct)
                # If cut_frac ≈ 0 (at floor), action has no effect — agent is stuck

            elif action == "CUT_TRANSPORT":
                agent.spending_pct["transport"] = max(2.0, agent.spending_pct["transport"] - 5.0)

            elif action == "CUT_OTHER":
                agent.spending_pct["other"] = max(5.0, agent.spending_pct["other"] - 5.0)

            elif action == "PROTECT_SAVINGS":
                pass

            elif action == "SEEK_EXTRA_INCOME":
                from behavioral_model import extra_income_gain_tl
                weekly_inc = agent.monthly_income_tl / 4.0
                gain = extra_income_gain_tl(agent, weekly_inc)
                agent.savings_tl += gain * 0.6  # 60% to savings, 40% covers extra costs

            elif action == "HELP_NEIGHBOR":
                self.help_count += 1
                cost = agent.monthly_income_tl * 0.05 / 4.0
                agent.savings_tl = max(0, agent.savings_tl - cost)

            elif action == "ASK_HELP":
                pass

            elif action == "PROTEST":
                self.protest_count += 1

            elif action == "PLAN_MIGRATE":
                agent.migration_intent = True
                self.migration_count += 1

            elif action == "COMPLY":
                agent.stress = max(0.0, agent.stress - 0.02)

            elif action == "STOCKPILE":
                agent.spending_pct["food"] = min(60.0, agent.spending_pct["food"] + 3.0)
                agent.savings_tl = max(0, agent.savings_tl - agent.monthly_income_tl * 0.08 / 4.0)

            elif action == "NO_CHANGE":
                pass

        for i, agent in enumerate(self.agents):
            weekly_expenses = agent.monthly_expenses_tl / 4.0 * self.inflation
            weekly_income = agent.monthly_income_tl / 4.0

            if not agent.lost_job and self.unemployment_rate > 0.10:
                excess = self.unemployment_rate - 0.10
                if self.rng.random() < excess * 0.5:
                    agent.lost_job = True
                    weekly_income = 0

            if agent.lost_job:
                weekly_income = 0

            if self.gov_aid_active and agent.quintile <= 2:
                weekly_income += self.gov_aid_amount_tl / 4.0

            agent.savings_tl += weekly_income - weekly_expenses

            action_taken = agent_actions[i].upper().strip() if i < len(agent_actions) else ""
            if action_taken != "PROTECT_SAVINGS":
                inflation_erosion = (self.inflation - 1.0) * 0.005
                agent.savings_tl *= (1.0 - inflation_erosion)

            agent.savings_tl = max(-agent.monthly_income_tl * 3, agent.savings_tl)

            financial_pressure = max(0, -agent.net_monthly_tl) / agent.monthly_income_tl
            neighbor_stress = self._avg_neighbor_stress(i)
            crisis_stress = agent.crisis_exposure / MAX_TICKS

            agent.stress = min(1.0, agent.stress
                               + financial_pressure * 0.05
                               + neighbor_stress * 0.03
                               + crisis_stress * 0.01)
            agent.stress = max(0.0, agent.stress)

            agent.crisis_exposure += 0.1 * self.inflation

            # Update emotional state using the observation snapshot from this tick
            if obs_snapshots and i < len(obs_snapshots):
                obs_snap = obs_snapshots[i]
            else:
                obs_snap = self.get_observation(i)
            neighbor_ems = self._avg_neighbor_emotions(i)
            agent.emotional_state = update_emotions(
                agent.emotional_state, obs_snap, neighbor_ems
            )

    def _apply_crisis_event(self):
        # If a scenario loader is present, delegate entirely to it
        if self._scenario is not None:
            state = self._scenario.get_tick_state(self.tick)
            self.inflation = state.get("inflation", self.inflation)
            self.unemployment_rate = state.get("unemployment_rate", self.unemployment_rate)
            self.gov_aid_active = state.get("gov_aid_active", self.gov_aid_active)
            self.gov_aid_amount_tl = state.get("gov_aid_amount_tl", self.gov_aid_amount_tl)
            return
        # Fallback: hardcoded Turkey crisis (backward compat)
        if self.tick == 1:
            self.inflation = 1.5
        elif self.tick == 3:
            self.inflation = 1.65
        elif self.tick == 5:
            self.inflation = 1.80
        elif self.tick == 8:
            self.unemployment_rate = 0.14
        elif self.tick == 10:
            self.inflation = 2.0
        elif self.tick == 13:
            self.gov_aid_active = True
            self.gov_aid_amount_tl = 5000
            self.inflation = 2.1
        elif self.tick == 15:
            self.unemployment_rate = 0.17
        elif self.tick == 18:
            self.inflation = 2.8
        elif self.tick == 20:
            self.inflation = 3.0
        elif self.tick == 23:
            self.inflation = 3.2
        elif self.tick == 25:
            self.unemployment_rate = 0.19
        elif self.tick == 28:
            self.gov_aid_active = False
            self.inflation = 3.4
        elif self.tick == 30:
            self.inflation = 3.5
            self.unemployment_rate = 0.20

    def get_observation(self, agent_index: int) -> dict:
        agent = self.agents[agent_index]

        neighbor_actions = {}
        for ni in agent.neighbors:
            na = self.agents[ni].last_action
            neighbor_actions[na] = neighbor_actions.get(na, 0) + 1

        if self._scenario is not None:
            event_text = self._scenario.get_event_text(self.tick)
        else:
            event_text = CRISIS_EVENTS.get(self.tick, "Bu hafta yeni bir büyük gelişme yok.")

        weekly_income = agent.monthly_income_tl / 4.0
        if agent.lost_job:
            weekly_income = 0
        weekly_expenses = agent.monthly_expenses_tl / 4.0 * self.inflation

        # Computed decision signals
        financial_gap = weekly_income - weekly_expenses  # negative = deficit
        savings_weeks = agent.savings_tl / max(weekly_expenses, 1)
        if financial_gap < -weekly_income * 0.05:
            savings_trend = "declining"
        elif financial_gap > weekly_income * 0.05:
            savings_trend = "growing"
        else:
            savings_trend = "stable"

        n_neighbors = max(len(agent.neighbors), 1)
        protest_n = neighbor_actions.get("PROTEST", 0)
        help_n = (neighbor_actions.get("HELP_NEIGHBOR", 0)
                  + neighbor_actions.get("ASK_HELP", 0))
        active_n = sum(v for k, v in neighbor_actions.items() if k != "NO_CHANGE")

        return {
            "tick": self.tick,
            "crisis_event": event_text,
            "monthly_income_tl": round(agent.monthly_income_tl),
            "weekly_income_tl": round(weekly_income),
            "weekly_expenses_tl": round(weekly_expenses),
            "financial_gap_weekly_tl": round(financial_gap),
            "savings_tl": round(agent.savings_tl),
            "savings_weeks_remaining": round(savings_weeks, 1),
            "savings_trend": savings_trend,
            "lost_job": agent.lost_job,
            "income_quintile": agent.quintile,
            "spending_pct": {k: round(v, 1) for k, v in agent.spending_pct.items()},
            "inflation_multiplier": round(self.inflation, 2),
            "unemployment_rate_pct": round(self.unemployment_rate * 100, 1),
            "gov_aid_active": self.gov_aid_active,
            "previous_action": agent.last_action,
            "neighbor_actions": neighbor_actions,
            "neighbors_protesting": protest_n,
            "neighbors_migrating": neighbor_actions.get("PLAN_MIGRATE", 0),
            "neighbors_helping": neighbor_actions.get("HELP_NEIGHBOR", 0),
            "neighbor_protest_pct": round(protest_n / n_neighbors, 2),
            "neighbor_help_pct": round(help_n / n_neighbors, 2),
            "neighbor_active_pct": round(active_n / n_neighbors, 2),
            "stress_level": round(agent.stress, 2),
            "migration_intent": agent.migration_intent,
            "community_protest_rate": round(self.protest_count / max(1, self.num_agents), 2),
            "community_migration_rate": round(self.migration_count / max(1, self.num_agents), 2),
            "emotional_state": agent.emotional_state.to_dict(),
            # Household context (for demo visualization)
            "household_size": agent.household_size,
            "n_children": agent.n_children,
            "n_elderly": agent.n_elderly,
            "has_health_condition": agent.has_health_condition,
            "housing": agent.housing,
            "food_floor_weekly_tl": round(agent.food_floor_weekly_tl),
            "max_food_cut_fraction": round(agent.max_food_cut_fraction, 3),
        }

    def _avg_neighbor_stress(self, agent_index: int) -> float:
        agent = self.agents[agent_index]
        if not agent.neighbors:
            return 0.0
        return sum(self.agents[n].stress for n in agent.neighbors) / len(agent.neighbors)
