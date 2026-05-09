"""
Simple grid-world environment for the fly simulation.
Generates per-tick sensory state dicts for each agent.
"""

import random
from config import GRID_WIDTH, GRID_HEIGHT, RANDOM_SEED

VALID_ACTIONS = {"FEED", "GROOM", "WALK", "ESCAPE", "APPROACH_FLY", "AVOID_FLY", "IDLE"}
DIRECTIONS = ["north", "south", "east", "west", "none"]


class Environment:
    """
    Maintains world state and produces sensory observations per agent per tick.

    World state:
      - A set of food source positions (sugar patches)
      - Whether bitter compound is present near each food source
      - Predator presence (random, low probability each tick)
      - Dust events (random bursts)
      - Agent positions
    """

    def __init__(self, num_agents: int, seed: int = RANDOM_SEED):
        self.rng = random.Random(seed)
        self.num_agents = num_agents
        self.tick = 0

        # Place agents at random starting positions
        self.positions: list[list[int]] = [
            [self.rng.randint(0, GRID_WIDTH - 1), self.rng.randint(0, GRID_HEIGHT - 1)]
            for _ in range(num_agents)
        ]

        # Hunger levels (0-10); agents start moderately hungry
        self.hunger: list[float] = [self.rng.uniform(3, 7) for _ in range(num_agents)]

        # Dust levels per agent (0-10)
        self.dust: list[float] = [0.0] * num_agents

        # Place 3 sugar food sources on the grid
        self.food_sources: list[dict] = [
            {
                "pos": [self.rng.randint(0, GRID_WIDTH - 1), self.rng.randint(0, GRID_HEIGHT - 1)],
                "bitter": self.rng.random() < 0.3,   # 30% chance of bitter compound
            }
            for _ in range(3)
        ]

        # Global predator state (shared for this tick)
        self.predator_visible: bool = False

    # ------------------------------------------------------------------
    # Tick update
    # ------------------------------------------------------------------

    def step(self, agent_actions: list[str]) -> None:
        """
        Advance environment one tick given the list of actions each agent took.
        Updates hunger, positions, dust, predator state.
        """
        self.tick += 1

        # --- predator: ~10% chance each tick ---
        self.predator_visible = self.rng.random() < 0.10

        # --- process each agent ---
        for i, action in enumerate(agent_actions):
            action = action.upper().strip()

            if action == "FEED":
                # Reduce hunger by 1.5 if actually on/near food
                if self._sugar_nearby(i):
                    self.hunger[i] = max(0.0, self.hunger[i] - 1.5)
                # Dust increases slightly while feeding (not grooming)
                self.dust[i] = min(10.0, self.dust[i] + self.rng.uniform(0, 0.3))

            elif action == "GROOM":
                # Grooming clears dust
                self.dust[i] = max(0.0, self.dust[i] - self.rng.uniform(2, 4))
                # Hunger rises slightly (not feeding)
                self.hunger[i] = min(10.0, self.hunger[i] + 0.2)

            elif action == "WALK":
                # Move one step in a random direction
                dx, dy = self.rng.choice([(0,1),(0,-1),(1,0),(-1,0)])
                self.positions[i][0] = (self.positions[i][0] + dx) % GRID_WIDTH
                self.positions[i][1] = (self.positions[i][1] + dy) % GRID_HEIGHT
                self.hunger[i] = min(10.0, self.hunger[i] + 0.3)
                self.dust[i] = min(10.0, self.dust[i] + self.rng.uniform(0, 0.5))

            elif action == "ESCAPE":
                # Teleport away (jump/flight); resets position randomly
                self.positions[i] = [
                    self.rng.randint(0, GRID_WIDTH - 1),
                    self.rng.randint(0, GRID_HEIGHT - 1),
                ]
                self.hunger[i] = min(10.0, self.hunger[i] + 0.4)

            elif action in ("APPROACH_FLY", "AVOID_FLY", "IDLE"):
                self.hunger[i] = min(10.0, self.hunger[i] + 0.15)

            # Random dust burst (environmental, ~15% per tick per agent)
            if self.rng.random() < 0.15:
                self.dust[i] = min(10.0, self.dust[i] + self.rng.uniform(1, 3))

        # Passive hunger increase each tick for all agents
        for i in range(self.num_agents):
            self.hunger[i] = min(10.0, self.hunger[i] + 0.5)

    # ------------------------------------------------------------------
    # Observation generation
    # ------------------------------------------------------------------

    def get_observation(self, agent_index: int) -> dict:
        """Return the sensory state dict for one agent at the current tick."""
        i = agent_index
        pos = self.positions[i]

        sugar_nearby, bitter_detected = self._sugar_and_bitter(i)
        food_direction = self._food_direction(i)
        nearby_count = self._count_nearby_flies(i, radius=3)

        return {
            "sugar_nearby":    sugar_nearby,
            "bitter_detected": bitter_detected,
            "dust_level":      round(self.dust[i], 1),
            "predator_visible": self.predator_visible,
            "nearby_flies":    nearby_count,
            "hunger_level":    round(self.hunger[i], 1),
            "current_position": list(pos),
            "food_direction":  food_direction,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _sugar_nearby(self, i: int, radius: int = 3) -> bool:
        return any(
            self._dist(self.positions[i], fs["pos"]) <= radius
            for fs in self.food_sources
        )

    def _sugar_and_bitter(self, i: int, radius: int = 3) -> tuple[bool, bool]:
        """Return (sugar_nearby, bitter_detected) for agent i."""
        for fs in self.food_sources:
            if self._dist(self.positions[i], fs["pos"]) <= radius:
                return True, fs["bitter"]
        return False, False

    def _food_direction(self, i: int) -> str:
        """Cardinal direction toward the nearest food source, or 'none'."""
        pos = self.positions[i]
        nearest = min(self.food_sources, key=lambda fs: self._dist(pos, fs["pos"]))
        d = self._dist(pos, nearest["pos"])
        if d == 0:
            return "none"
        dx = nearest["pos"][0] - pos[0]
        dy = nearest["pos"][1] - pos[1]
        if abs(dx) >= abs(dy):
            return "east" if dx > 0 else "west"
        return "south" if dy > 0 else "north"

    def _count_nearby_flies(self, i: int, radius: int = 3) -> int:
        return sum(
            1 for j, p in enumerate(self.positions)
            if j != i and self._dist(self.positions[i], p) <= radius
        )

    @staticmethod
    def _dist(a: list[int], b: list[int]) -> float:
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
