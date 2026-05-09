"""
scenarios/loader.py — Load a scenario JSON and serve crisis timeline data.

Usage:
    from scenarios.loader import ScenarioLoader
    s = ScenarioLoader("scenarios/turkey_economic_crisis.json")
    state = s.get_tick_state(tick=15)
    # {"inflation": 2.1, "unemployment_rate": 0.17, "gov_aid_active": True, "gov_aid_amount_tl": 5000}
"""
import json
import os


class ScenarioLoader:
    def __init__(self, path: str):
        if not os.path.isabs(path):
            base = os.path.dirname(os.path.abspath(__file__))
            path = os.path.join(base, os.path.basename(path))
            # also try full relative path from human-sim/
            if not os.path.exists(path):
                path = os.path.join(os.path.dirname(base), path)

        with open(path, encoding="utf-8") as f:
            self.data = json.load(f)

        self.name: str = self.data["name"]
        self.description: str = self.data["description"]
        self.duration_ticks: int = self.data["duration_ticks"]
        self.backtesting: dict = self.data.get("backtesting", {})
        self.variant_modifiers: dict = self.data.get("variant_modifiers", {})

        # event texts keyed by tick int
        self._events: dict[int, str] = {
            int(k): v for k, v in self.data["events"].items()
        }

        # crisis timeline: list of state snapshots, sorted by tick ascending
        self._timeline: list[dict] = sorted(
            self.data["crisis_timeline"], key=lambda e: e["tick"]
        )

    def get_event_text(self, tick: int) -> str:
        return self._events.get(tick, "Bu hafta yeni bir büyük gelişme yok.")

    def get_tick_state(self, tick: int) -> dict:
        """
        Return the most recent crisis state at or before this tick.
        Fields: inflation, unemployment_rate, gov_aid_active, gov_aid_amount_tl
        """
        result = self._timeline[0]
        for entry in self._timeline:
            if entry["tick"] <= tick:
                result = entry
            else:
                break
        return result

    def apply_variant(self, variant: str) -> "ScenarioLoader":
        """
        Return a modified copy of this loader with variant adjustments applied.
        E.g. variant='no_aid' disables government aid across all timeline entries.
        """
        if variant not in self.variant_modifiers:
            raise ValueError(
                f"Variant '{variant}' not found. Available: {list(self.variant_modifiers)}"
            )
        mod = self.variant_modifiers[variant]
        import copy
        clone = copy.deepcopy(self)
        clone.name = f"{self.name} [{variant}]"

        if mod.get("disable_gov_aid"):
            for entry in clone._timeline:
                entry["gov_aid_active"] = False
                entry["gov_aid_amount_tl"] = 0

        if "gov_aid_start_tick" in mod:
            new_start = mod["gov_aid_start_tick"]
            # Find the aid amount from the original scenario
            aid_amount = next(
                (e["gov_aid_amount_tl"] for e in clone._timeline if e.get("gov_aid_active")),
                5000
            )
            # Find when aid originally ENDS: first non-active tick AFTER the original aid period starts
            original_aid_start = next(
                (e["tick"] for e in clone._timeline if e.get("gov_aid_active")), None
            )
            if original_aid_start is not None:
                aid_stop_tick = next(
                    (e["tick"] for e in clone._timeline
                     if not e.get("gov_aid_active") and e["tick"] > original_aid_start),
                    None
                )
            else:
                aid_stop_tick = None
            for entry in clone._timeline:
                t = entry["tick"]
                if t >= new_start and (aid_stop_tick is None or t < aid_stop_tick):
                    entry["gov_aid_active"] = True
                    if entry["gov_aid_amount_tl"] == 0:
                        entry["gov_aid_amount_tl"] = aid_amount
                elif t < new_start:
                    entry["gov_aid_active"] = False
                    entry["gov_aid_amount_tl"] = 0

        if "inflation_multiplier" in mod:
            factor = mod["inflation_multiplier"]
            for entry in clone._timeline:
                entry["inflation"] = round(entry["inflation"] * factor, 2)

        return clone
