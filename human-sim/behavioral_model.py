"""
Multi-Country Behavioral Decision Model
-----------------------------------------
Unified model drawing from real survey datasets across multiple countries.
Each country has its own behavioral profile derived from actual respondents.

Datasets:
  Turkey   — WVS Wave 7 (2018), n=2,415  [WVS_Wave_7_Turkey_Csv_v5.1.csv]
  Nigeria  — Afrobarometer Round 10 (2024), n=1,600  [NIG_R10...csv]
  Argentina — WVS Wave 7 (2017), n=? [drop WVS_Wave_7_Argentina_Csv*.csv]
  Egypt    — WVS Wave 7 (2018), n=? [drop WVS_Wave_7_Egypt_Csv*.csv]

Behavioral dimensions extracted per country x quintile:
  protest_propensity    — % who have done / would do demonstrations
  institutional_trust   — 0-1, government + parliament + police trust
  financial_distress    — % experiencing severe financial deprivation
  savings_consciousness — tendency to save / protect financial buffer
  migration_propensity  — intent to leave / seek external solutions
  social_solidarity     — community help behavior
  religious_coping      — use religion as stress buffer (affects COMPLY)
"""

import csv
import os
import glob
import random
from dataclasses import dataclass, field

# ── Optional modules: cognitive load + TRIBE v2 emotional grounding ───────────
try:
    from cognitive_load import compute_bandwidth, apply_bandwidth_to_probs
    _HAS_COGNITIVE_LOAD = True
except ImportError:
    _HAS_COGNITIVE_LOAD = False

try:
    from tribe_emotions import get_event_emotion_delta, classify_event
    _HAS_TRIBE_EMOTIONS = True
except ImportError:
    _HAS_TRIBE_EMOTIONS = False


def _apply_tribe_to_probs(probs: dict, delta: dict) -> dict:
    """
    Modulate action probability distribution using TRIBE v2 neural emotion deltas.

    Emotion → action mapping (appraisal theory + behavioral economics):
      fear↑   → self-protection: PROTECT_SAVINGS↑, CUT_FOOD↑, CUT_TRANSPORT↑, STOCKPILE↑
      anger↑  → collective action: PROTEST↑, HELP_NEIGHBOR↑
      desp↑   → escape: PLAN_MIGRATE↑, ASK_HELP↑
      hope↑   → constructive: COMPLY↑, SEEK_EXTRA_INCOME↑, NO_CHANGE↑
      hope↓   → loss-induced collective anger: PROTEST↑ secondary, COMPLY↓

    Multiplier formula: prob × (1 + emotion_delta × scale)
    Scale chosen so a +0.2 delta (typical for a moderate crisis event) produces
    a ~15-40% probability shift — meaningful but not overriding WVS base rates.
    """
    fear  = max(0.0, delta.get("fear",        0.0))
    anger = max(0.0, delta.get("anger",       0.0))
    desp  = max(0.0, delta.get("desperation", 0.0))
    hope  = delta.get("hope", 0.0)          # can be negative

    modified = dict(probs)

    # Fear → threat-response / austerity
    for action, scale in [
        ("PROTECT_SAVINGS", 1.4),
        ("CUT_FOOD",        0.9),
        ("CUT_TRANSPORT",   0.8),
        ("CUT_OTHER",       0.6),
        ("STOCKPILE",       0.7),
    ]:
        if action in modified:
            modified[action] = modified[action] * (1.0 + fear * scale)

    # Anger → collective mobilization
    for action, scale in [
        ("PROTEST",       2.0),
        ("HELP_NEIGHBOR", 0.6),
    ]:
        if action in modified:
            modified[action] = modified[action] * (1.0 + anger * scale)

    # Desperation → escape / help-seeking
    for action, scale in [
        ("PLAN_MIGRATE", 2.5),
        ("ASK_HELP",     1.2),
    ]:
        if action in modified:
            modified[action] = modified[action] * (1.0 + desp * scale)

    # Hope (positive or negative)
    if hope > 0:
        for action, scale in [
            ("COMPLY",            1.5),
            ("SEEK_EXTRA_INCOME", 0.9),
            ("NO_CHANGE",         0.6),
        ]:
            if action in modified:
                modified[action] = modified[action] * (1.0 + hope * scale)
    else:
        hope_loss = abs(hope)
        if "PROTEST" in modified:
            modified["PROTEST"] = modified["PROTEST"] * (1.0 + hope_loss * 0.8)
        if "COMPLY" in modified:
            modified["COMPLY"] = modified["COMPLY"] * max(0.1, 1.0 - hope_loss * 0.5)

    total = sum(modified.values())
    if total <= 0:
        return probs
    return {a: v / total for a, v in modified.items()}

MISSING_STR = {"", "-1", "-2", "-3", "-4", "-5", "Don't know",
               "Refused to answer", "Refused", "Not applicable",
               "Not Applicable", "Not asked in country"}

MISSING_FLOAT = {-1.0, -2.0, -3.0, -4.0, -5.0, -99.0}


def _sf(row, col, default=-1.0):
    """Safe float extraction."""
    v = row.get(col, "")
    if v in MISSING_STR:
        return default
    try:
        f = float(v)
        return default if f in MISSING_FLOAT else f
    except (ValueError, TypeError):
        return default


@dataclass
class BehavioralProfile:
    """
    Unified behavioral parameters for a demographic group (country x quintile).
    All values 0-1 unless noted.
    """
    country: str
    quintile: int
    n: int = 0

    protest_propensity: float = 0.20      # P(attend demo | crisis)
    institutional_trust: float = 0.50     # trust in government/parliament
    financial_distress: float = 0.30      # % with severe deprivation
    savings_consciousness: float = 0.15   # tendency to protect savings
    migration_propensity: float = 0.05    # intent to emigrate
    social_solidarity: float = 0.20       # community help propensity
    religious_coping: float = 0.40        # use faith under stress → COMPLY
    food_priority: float = 0.70           # protection of food spending


# ─────────────────────────────────────────────────────────────────────────────
# WVS PARSER (Turkey, Argentina, Egypt — same survey instrument)
# ─────────────────────────────────────────────────────────────────────────────

def _load_wvs(path: str, country: str) -> dict[int, BehavioralProfile]:
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            rows.append(row)

    buckets: dict[int, list] = {q: [] for q in range(1, 6)}
    for row in rows:
        decile = _sf(row, "Q288")
        if decile <= 0:
            continue
        q = min(5, max(1, int((decile - 1) // 2) + 1))
        buckets[q].append(row)

    profiles = {}
    for q, recs in buckets.items():
        n = len(recs)
        if n == 0:
            profiles[q] = BehavioralProfile(country=country, quintile=q)
            continue

        # Protest: Q211 (lawful demo: 1=done, 2=might, 3=never)
        q211 = [_sf(r, "Q211") for r in recs if _sf(r, "Q211") > 0]
        protest = sum(1 for v in q211 if v in (1, 2)) / max(len(q211), 1)

        # Petition / soft collective: Q209
        q209 = [_sf(r, "Q209") for r in recs if _sf(r, "Q209") > 0]
        soft = sum(1 for v in q209 if v in (1, 2)) / max(len(q209), 1)

        # Trust: Q71 govt, Q72 parliament, Q73 parties, Q74 civil service
        # Scale 1=great deal, 4=none → invert to 0-1
        trust_vals = []
        for r in recs:
            tv = [_sf(r, f"Q{c}") for c in [71, 72, 73, 74]
                  if _sf(r, f"Q{c}") > 0]
            if tv:
                trust_vals.append((5 - sum(tv) / len(tv)) / 4.0)
        trust = sum(trust_vals) / max(len(trust_vals), 1)

        # Savings: Q47 (1=saved, 2=got by, 3=spent, 4=borrowed)
        q47 = [_sf(r, "Q47") for r in recs if _sf(r, "Q47") > 0]
        savings = sum(1 for v in q47 if v == 1) / max(len(q47), 1)
        distress = sum(1 for v in q47 if v >= 3) / max(len(q47), 1)

        # Migration: Q214 (unofficial strikes/extreme action → exit behavior)
        q214 = [_sf(r, "Q214") for r in recs if _sf(r, "Q214") > 0]
        migration = sum(1 for v in q214 if v == 1) / max(len(q214), 1)

        # Religious coping: Q6 (importance of religion, 1-4, 1=very important)
        q6 = [_sf(r, "Q6") for r in recs if _sf(r, "Q6") > 0]
        religion = sum(1 for v in q6 if v <= 2) / max(len(q6), 1)

        # Social solidarity: Q57-Q60 interpersonal trust
        trust_p = []
        for r in recs:
            v = _sf(r, "Q57")
            if v > 0:
                trust_p.append(1.0 if v == 1 else 0.0)
        solidarity = sum(trust_p) / max(len(trust_p), 1) * 0.5 + soft * 0.15

        profiles[q] = BehavioralProfile(
            country=country, quintile=q, n=n,
            protest_propensity=round(protest, 4),
            institutional_trust=round(trust, 4),
            financial_distress=round(distress, 4),
            savings_consciousness=round(savings, 4),
            migration_propensity=round(migration, 4),
            social_solidarity=round(min(1.0, solidarity), 4),
            religious_coping=round(religion, 4),
            food_priority=round(0.5 + (5 - q) * 0.08, 4),  # Q1 protects food most
        )

    return profiles


# ─────────────────────────────────────────────────────────────────────────────
# AFROBAROMETER PARSER (Nigeria Round 10)
# ─────────────────────────────────────────────────────────────────────────────

def _afrobarometer_quintile(row: dict) -> int:
    """
    Proxy wealth quintile from Q7E (gone without cash income):
      Always → Q1, Many times → Q2, Several times → Q3,
      Just once/twice → Q4, Never → Q5
    """
    v = row.get("Q7E", "")
    if "Always" in v:
        return 1
    if "Many times" in v:
        return 2
    if "Several times" in v:
        return 3
    if "once or twice" in v:
        return 4
    if "Never" in v:
        return 5
    return 3  # unknown → median


def _load_afrobarometer_nigeria(path: str) -> dict[int, BehavioralProfile]:
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    buckets: dict[int, list] = {q: [] for q in range(1, 6)}
    for row in rows:
        q = _afrobarometer_quintile(row)
        buckets[q].append(row)

    profiles = {}
    for q, recs in buckets.items():
        n = len(recs)
        if n == 0:
            profiles[q] = BehavioralProfile(country="Nigeria", quintile=q)
            continue

        # Protest: Q8B attended demonstration
        # Values: 'No', 'Yes, once or twice', 'Yes, several times', 'Yes, often'
        q8b = [r.get("Q8B", "") for r in recs]
        protest = sum(1 for v in q8b if "Yes" in v) / max(n, 1)

        # Institutional trust: Q16B (trust govt to act in interest)
        # Values: 'Not at all'(0), 'A little bit'(0.33), 'Somewhat'(0.67), 'A lot'(1)
        trust_map = {"Not at all": 0.0, "A little bit": 0.25,
                     "Somewhat": 0.60, "A lot": 1.0}
        q16b = [trust_map[r["Q16B"]] for r in recs
                if r.get("Q16B", "") in trust_map]
        trust = sum(q16b) / max(len(q16b), 1)

        # Financial distress: Q7A (gone without food) severe cases
        severe_food = sum(
            1 for r in recs
            if r.get("Q7A", "") in ("Many times", "Always")
        ) / max(n, 1)

        # Savings consciousness: inverse of cash deprivation (Q7E Never)
        savings = sum(1 for r in recs if "Never" in r.get("Q7E", "")) / max(n, 1)

        # Migration intent: derived — high distress + low trust proxy
        # No direct migration question in this round; use Q27 (governance pref)
        # "Agree with 2" (prefer strong leader over democracy) → higher exit intent
        migration = (
            sum(1 for r in recs if "Agree with 2" in r.get("Q27", "")) / max(n, 1)
        ) * 0.3

        # Religious coping: Q97 (religion affiliation — most Nigerians deeply religious)
        religious = sum(
            1 for r in recs
            if any(x in r.get("Q97", "") for x in
                   ["Christian", "Muslim", "Catholic", "Sunni", "Anglican",
                    "Pentecostal", "Baptist", "Methodist"])
        ) / max(n, 1)

        # Social solidarity: Q8A (joined others to raise issue)
        q8a = [r.get("Q8A", "") for r in recs]
        solidarity = sum(1 for v in q8a if "Yes" in v) / max(n, 1)

        profiles[q] = BehavioralProfile(
            country="Nigeria", quintile=q, n=n,
            protest_propensity=round(protest, 4),
            institutional_trust=round(trust, 4),
            financial_distress=round(severe_food, 4),
            savings_consciousness=round(savings, 4),
            migration_propensity=round(min(0.3, migration), 4),
            social_solidarity=round(solidarity, 4),
            religious_coping=round(religious, 4),
            food_priority=round(0.5 + (5 - q) * 0.08, 4),
        )

    return profiles


# ─────────────────────────────────────────────────────────────────────────────
# ARAB BAROMETER PARSER (Wave VI, Parts 1–3)
# Country codes: 1=Algeria, 7=Iraq, 8=Jordan, 10=Lebanon, 11=Libya,
#                13=Morocco, 21=Tunisia
# ─────────────────────────────────────────────────────────────────────────────

_AB_COUNTRY_MAP = {
    "1": "Algeria", "7": "Iraq", "8": "Jordan",
    "10": "Lebanon", "11": "Libya", "13": "Morocco", "21": "Tunisia",
}
# ISO code aliases for Arab Barometer countries (used when running with --country flag)
_AB_ISO_ALIASES = {
    "1": "DZA",   # Algeria
    "7": "IRQ",   # Iraq
    "8": "JOR",   # Jordan
    "10": "LBN",  # Lebanon
    "11": "LBY",  # Libya
    "13": "MAR",  # Morocco
    "21": "TUN",  # Tunisia
}

def _ab_quintile(q1001_val: str) -> int:
    """Map Q1001 income code (20,25,30,35,40,50) to quintile 1-5."""
    try:
        v = int(float(q1001_val))
    except (ValueError, TypeError):
        return 3
    if v <= 20: return 1
    if v <= 25: return 2
    if v <= 35: return 3
    if v <= 40: return 4
    return 5


def _load_arab_barometer(path: str) -> dict[str, dict[int, BehavioralProfile]]:
    """
    Parse an Arab Barometer Wave 6 CSV.
    Returns {country_code → {quintile → BehavioralProfile}}.
    Key columns:
      COUNTRY, Q1001 (income), Q1002 (econ: 1=good,2=bad),
      Q201A_1 (gov trust: 1=great deal,4=none),
      Q201A_2 (parliament trust),
      Q609 (protest: 1=done, 2=might, 3=never),
      Q210 (migration: 1=no, 2-4=some/yes intent)
    """
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    # Group by (country, quintile)
    buckets: dict[str, dict[int, list]] = {}
    for row in rows:
        c_code = row.get("COUNTRY", "").strip()
        if c_code not in _AB_COUNTRY_MAP:
            continue
        q = _ab_quintile(row.get("Q1001", ""))
        buckets.setdefault(c_code, {q: [] for q in range(1, 6)})
        for qq in range(1, 6):
            buckets[c_code].setdefault(qq, [])
        buckets[c_code][q].append(row)

    result: dict[str, dict[int, BehavioralProfile]] = {}
    for c_code, qbuckets in buckets.items():
        country_name = _AB_COUNTRY_MAP[c_code]
        profiles = {}
        for q, recs in qbuckets.items():
            n = len(recs)
            if n == 0:
                profiles[q] = BehavioralProfile(country=country_name, quintile=q)
                continue

            # Protest: Q609=1 (done), 2 (might) → protested or would protest
            q609 = [r.get("Q609", "") for r in recs]
            protest = sum(1 for v in q609 if v in ("1", "2")) / max(n, 1)

            # Trust: Q201A_1 (gov) + Q201A_2 (parliament), 1=great deal,4=none → invert
            trust_vals = []
            for r in recs:
                tv = []
                for col in ("Q201A_1", "Q201A_2"):
                    raw = r.get(col, "")
                    try:
                        fv = float(raw)
                        if 1.0 <= fv <= 4.0:
                            tv.append(fv)
                    except (ValueError, TypeError):
                        pass
                if tv:
                    trust_vals.append((5.0 - sum(tv) / len(tv)) / 4.0)
            trust = sum(trust_vals) / max(len(trust_vals), 1)

            # Distress: Q1002=2 (bad economic situation)
            q1002 = [r.get("Q1002", "") for r in recs]
            distress = sum(1 for v in q1002 if v == "2") / max(n, 1)

            # Migration intent: Q210=2,3,4 (maybe/likely/definitely leaving)
            q210 = [r.get("Q210", "") for r in recs]
            migration = sum(1 for v in q210 if v in ("2", "3", "4")) / max(n, 1)

            profiles[q] = BehavioralProfile(
                country=country_name, quintile=q, n=n,
                protest_propensity=round(protest, 4),
                institutional_trust=round(trust, 4),
                financial_distress=round(distress, 4),
                savings_consciousness=round(0.3 - distress * 0.15, 4),
                # Lebanon AB Wave VI: 77.8% expressed emigration intent.
                # Multiplier raised from 0.4 → 0.7 to reflect severity of intent data;
                # cap raised from 0.5 → 0.75. Crisis ×8 multiplier in formula prevents
                # double-counting — base rate here is still pre-crisis survey data.
                migration_propensity=round(min(0.75, migration * 0.7), 4),
                social_solidarity=round(0.25 - (5 - q) * 0.02, 4),
                religious_coping=round(0.7, 4),  # MENA baseline
                food_priority=round(0.5 + (5 - q) * 0.08, 4),
            )
        result[c_code] = profiles

    return result


# ─────────────────────────────────────────────────────────────────────────────
# HOUSEHOLD FEASIBILITY CONSTRAINTS
# ─────────────────────────────────────────────────────────────────────────────

VALID_ACTIONS = {
    "CUT_FOOD", "CUT_TRANSPORT", "CUT_OTHER", "PROTECT_SAVINGS",
    "SEEK_EXTRA_INCOME", "HELP_NEIGHBOR", "ASK_HELP", "PROTEST",
    "PLAN_MIGRATE", "COMPLY", "STOCKPILE", "NO_CHANGE",
}


def get_feasible_actions(agent_state) -> set:
    """
    Returns subset of VALID_ACTIONS that are physically/demographically
    possible for this agent given their household constraints.
    """
    feasible = set(VALID_ACTIONS)

    # Can't meaningfully cut food if already near caloric floor
    if hasattr(agent_state, "max_food_cut_fraction"):
        if agent_state.max_food_cut_fraction < 0.03:
            feasible.discard("CUT_FOOD")

    # Health condition + young children = can't work extra jobs
    h = getattr(agent_state, "has_health_condition", False)
    kids = getattr(agent_state, "n_children", 0)
    age = getattr(agent_state, "age", 35)
    if h and kids >= 2:
        feasible.discard("SEEK_EXTRA_INCOME")
    if h and age > 68:
        feasible.discard("SEEK_EXTRA_INCOME")

    # Rural formal worker can't cut transport — it's how they get to work
    if (getattr(agent_state, "employment", "") == "employed_formal"
            and getattr(agent_state, "location", "") == "rural"):
        feasible.discard("CUT_TRANSPORT")

    # Critically low savings — can't afford to help neighbours
    savings = getattr(agent_state, "savings_tl", 0)
    income = getattr(agent_state, "monthly_income_tl", 1)
    if savings < income * 0.25:
        feasible.discard("HELP_NEIGHBOR")

    return feasible


def food_cut_amount(agent_state) -> float:
    """
    Actual fraction of food spending to cut this tick (0–1),
    bounded by how far above the caloric floor the agent currently is.
    """
    max_cut = getattr(agent_state, "max_food_cut_fraction", 0.2)
    stress = getattr(agent_state, "stress", 0.2)
    urgency = min(1.0, stress * 1.5)
    return min(max_cut, urgency * 0.25)   # cap at 25% per tick


def extra_income_gain_tl(agent_state, weekly_income_tl: float) -> float:
    """Realistic extra income based on education, age, employment."""
    base = weekly_income_tl * 0.15
    edu = getattr(agent_state, "education", "secondary")
    age = getattr(agent_state, "age", 35)
    edu_factor = {"primary": 0.4, "secondary": 0.7,
                  "university": 1.2, "postgrad": 1.6}.get(edu, 0.7)
    age_factor = 1.0 if 25 <= age <= 55 else (0.6 if age > 65 else 0.8)
    return base * edu_factor * age_factor


def migration_feasibility_score(agent_state) -> float:
    """0–1: how feasible is migration given household constraints."""
    score = 1.0
    score *= max(0.1, 1.0 - getattr(agent_state, "n_children", 0) * 0.25)
    score *= max(0.3, 1.0 - getattr(agent_state, "n_elderly", 0) * 0.3)
    if getattr(agent_state, "has_health_condition", False):
        score *= 0.5
    return score


# ─────────────────────────────────────────────────────────────────────────────
# UNIFIED MODEL
# ─────────────────────────────────────────────────────────────────────────────

class MultiCountryBehavioralModel:
    """
    Behavioral decision model grounded in survey data from multiple countries.
    Automatically loads all available country datasets at import time.
    """

    def __init__(self, data_dir: str = None):
        if data_dir is None:
            data_dir = os.path.dirname(os.path.abspath(__file__))

        # country_code → {quintile → BehavioralProfile}
        self.country_profiles: dict[str, dict[int, BehavioralProfile]] = {}
        self._load_all(data_dir)

    def _load_all(self, data_dir: str):
        # WVS Wave 7 — auto-load any country file matching the standard naming pattern
        # File format: WVS_Wave_7_[Country]_Csv_v5.1.csv (semicolon-delimited)
        _WVS_COUNTRY_CODES = {
            "Turkey": "TUR", "Argentina": "ARG", "Egypt": "EGY",
            "Lebanon": "LBN", "Pakistan": "PAK", "Brazil": "BRA",
            "South_Africa": "ZAF", "Mexico": "MEX", "Nigeria": "NGA_WVS",
            "Ghana": "GHA_WVS", "India": "IND", "Philippines": "PHL",
            "Kazakhstan": "KAZ", "Kyrgyzstan": "KGZ", "Tajikistan": "TJK",
            "Ukraine": "UKR", "Ethiopia": "ETH", "Zimbabwe": "ZWE",
            "Bolivia": "BOL", "Colombia": "COL", "Guatemala": "GTM",
            "Peru": "PER", "Chile": "CHL", "Ecuador": "ECU",
        }
        wvs_files = glob.glob(os.path.join(data_dir, "WVS_Wave_7_*_Csv_v5.1.csv"))
        for wvs_path in wvs_files:
            basename = os.path.basename(wvs_path)
            # Extract country from filename: WVS_Wave_7_[Country]_Csv_v5.1.csv
            country_part = basename.replace("WVS_Wave_7_", "").replace("_Csv_v5.1.csv", "")
            c_code = _WVS_COUNTRY_CODES.get(country_part, country_part[:3].upper())
            country_name = country_part.replace("_", " ")
            if c_code not in self.country_profiles:
                try:
                    self.country_profiles[c_code] = _load_wvs(wvs_path, country_name)
                    n = sum(p.n for p in self.country_profiles[c_code].values())
                    print(f"[BehavioralModel] {country_name} WVS: {n} respondents loaded")
                except Exception as e:
                    print(f"[BehavioralModel] WVS load warning ({basename}): {e}")

        # Nigeria Afrobarometer
        nig_paths = glob.glob(os.path.join(data_dir, "NIG_R*.csv"))
        if nig_paths:
            self.country_profiles["NGA"] = _load_afrobarometer_nigeria(nig_paths[0])
            n = sum(p.n for p in self.country_profiles["NGA"].values())
            print(f"[BehavioralModel] Nigeria Afrobarometer: {n} respondents loaded")

        # Arab Barometer Wave VI (Parts 1, 2, 3)
        ab_files = []
        for pat in ["Arab Barometer*Part 1*/*.csv", "Arab Barometer*Part 2*/*.csv",
                    "Arab Barometer*Part 3*/*.csv"]:
            ab_files.extend(glob.glob(os.path.join(data_dir, pat)))
        for ab_path in ab_files:
            try:
                country_data = _load_arab_barometer(ab_path)
                for c_code, profiles in country_data.items():
                    if c_code not in self.country_profiles:
                        self.country_profiles[c_code] = profiles
                        # Also register under ISO alias so --country LBN etc. works
                        iso = _AB_ISO_ALIASES.get(c_code)
                        if iso and iso not in self.country_profiles:
                            self.country_profiles[iso] = profiles
                        n = sum(p.n for p in profiles.values())
                        name = _AB_COUNTRY_MAP.get(c_code, c_code)
                        print(f"[BehavioralModel] {name} Arab Barometer: {n} respondents loaded")
                    # else: already loaded from another part, skip duplicate
            except Exception as e:
                print(f"[BehavioralModel] Arab Barometer load warning ({ab_path}): {e}")

        total = sum(
            sum(p.n for p in profs.values())
            for profs in self.country_profiles.values()
        )
        countries = list(self.country_profiles.keys())
        print(f"[BehavioralModel] Total: {total} real respondents across {countries}")

    def get_profile(self, country_code: str, quintile: int) -> BehavioralProfile:
        """Get behavioral profile for a country x quintile combination."""
        profiles = self.country_profiles.get(
            country_code,
            self.country_profiles.get("TUR", {})
        )
        return profiles.get(quintile, BehavioralProfile(
            country=country_code, quintile=quintile
        ))

    def get_action_probabilities(self, observation: dict, profile: dict,
                                 country: str = "TUR",
                                 agent_state=None) -> dict:
        """
        Returns action probability distribution.
        Combines WVS/Afrobarometer base rates with simulation state modulation.
        """
        q = observation.get("income_quintile", 3)
        bp = self.get_profile(country, q)

        # ── Situational signals ───────────────────────────────────────
        fin_gap = observation.get("financial_gap_weekly_tl", 0)
        weekly_inc = max(observation.get("weekly_income_tl", 1), 1)
        fin_pressure = max(0.0, -fin_gap / weekly_inc)

        savings_weeks = observation.get("savings_weeks_remaining", 10.0)
        inflation = observation.get("inflation_multiplier", 1.0)
        inflation_shock = max(0.0, inflation - 1.0)

        gov_aid = observation.get("gov_aid_active", False)
        lost_job = observation.get("lost_job", False)
        savings_trend = observation.get("savings_trend", "stable")
        stress = observation.get("stress_level", 0.1)
        tick = observation.get("tick", 1)
        neighbor_protest_pct = observation.get("neighbor_protest_pct", 0.0)
        granovetter_threshold = profile.get("granovetter_threshold", 0.5)

        # ── PROTEST ───────────────────────────────────────────────────
        granovetter_met = (
            1.0 if neighbor_protest_pct >= granovetter_threshold
            else (neighbor_protest_pct / max(granovetter_threshold, 0.01)) ** 2
        )
        # Cascade-amplified component (Granovetter threshold model)
        cascade_protest = (
            bp.protest_propensity
            * granovetter_met
            * (1.0 + stress * 0.5)
            * (1.0 + fin_pressure * 0.4)
            * (1.5 if lost_job else 1.0)
            * (1.0 - bp.institutional_trust * 0.3)
        )
        # Spontaneous activation — seeds the cascade (Granovetter 1978: threshold=0 agents)
        # Without this, granovetter_met=0 at tick 1 means protest can NEVER start (cold-start)
        # Gated by BOTH inflation level AND time: protests need sustained pressure to emerge
        # With 500 agents, per-agent probability must be tiny early (large-N effect)
        # Target: first protest tick 10-16 for Turkey 2023 (historical validation)
        # Low-trust populations (Lebanon, Tunisia — trust < 0.40) can mobilise on ANY shock,
        # not only sustained inflation. Their pre-crisis trust is already depleted; a single
        # political trigger (e.g. WhatsApp tax) is sufficient to cascade immediately.
        # High-trust populations (Turkey — trust > 0.40) need both sustained inflation AND time.
        if bp.institutional_trust < 0.40:
            # Any measurable event or stress is enough — bypass both gates
            any_shock = min(1.0, inflation_shock * 2.0 + stress * 0.5 + fin_pressure * 0.3)
            combined_gate = max(any_shock, 0.05)   # floor: always a tiny spontaneous chance
            if bp.protest_propensity > 0.3:
                # Political mobilization channel: pre-existing frustration means any
                # governance trigger (e.g. WhatsApp tax, bank freeze) can cascade immediately.
                # Lebanon Oct 17 2019: protests started same day as tax announcement.
                # Per-agent base rate = protest_propensity * 5% per tick (independent of
                # economic signals). This seeds the Granovetter cascade on week 1.
                political_channel = bp.protest_propensity * 0.05
                econ_channel = bp.protest_propensity * (0.015 + stress * 0.04 + fin_pressure * 0.04) * combined_gate
                spontaneous = max(political_channel, econ_channel)
            else:
                spontaneous = bp.protest_propensity * 0.004 * combined_gate
        else:
            inflation_gate = min(1.0, max(0.0, (inflation_shock - 0.5) * 2.5))
            time_gate = min(1.0, max(0.0, (tick - 8) / 8.0))
            combined_gate = inflation_gate * time_gate
            spontaneous = (
                bp.protest_propensity * (0.015 + stress * 0.04 + fin_pressure * 0.04)
                if bp.protest_propensity > 0.3
                else bp.protest_propensity * 0.004
            ) * combined_gate
        protest_prob = max(spontaneous, cascade_protest)

        # ── PLAN_MIGRATE ──────────────────────────────────────────────
        # Crisis-calibrated migration model.
        # Calibration targets:
        #   Turkey (trust≈0.66): 22-32% cumulative over 30 ticks
        #   Lebanon (trust≈0.29): 60-78% cumulative over 30 ticks
        #
        # Key driver: trust collapse (push factor) — low trust → strong emigration signal.
        # Power curve creates sharp differentiation between countries:
        #   Lebanon (trust=0.29): trust_collapse ≈ 0.60
        #   Turkey  (trust=0.66): trust_collapse ≈ 0.20   → ratio ~3x ✓
        trust_collapse = (1.0 - bp.institutional_trust) ** 1.5

        # Financial distress component — combines pressure + savings runway
        econ_distress = min(1.0,
            fin_pressure * 0.8 + (1.0 - min(savings_weeks, 8) / 8.0) * 0.4
        )

        # Intent accumulates as crisis persists (surveys show this pattern)
        time_build = min(2.0, 0.5 + tick / 20.0)   # 0.55 at tick 1, 2.0 at tick 30+

        # Scale factor: WVS survey captures pre-crisis baseline intent (~5-10%).
        # During a 30-week economic collapse, intent compounds to 22-78% historically.
        # Factor of 8 calibrated so: Turkey → ~25% cumulative, Lebanon → ~65% cumulative.
        migrate_prob = (
            bp.migration_propensity
            * 8.0               # crisis multiplier: WVS baseline × 8
            * trust_collapse    # LBN ≈0.60, TUR ≈0.20  → 3x country differentiation
            * econ_distress     # financial reality gate (0 if still afloat)
            * time_build        # accumulation: 0.55 wk1 → 2.0 wk30
            * (1.5 if lost_job else 1.0)
        )

        # ── COMPLY ────────────────────────────────────────────────────
        compliance_decay = max(0.0, 1.0 - tick / 25.0)
        religious_boost = bp.religious_coping * 0.2
        comply_prob = (
            bp.institutional_trust
            * compliance_decay
            * (1.5 if gov_aid else 0.4)
            * (1.0 - fin_pressure * 0.5)
            + religious_boost
        )

        # ── PROTECT_SAVINGS ───────────────────────────────────────────
        savings_factor = (
            1.8 if savings_trend == "declining" else
            0.7 if savings_trend == "growing" else 1.0
        )
        protect_prob = (
            bp.savings_consciousness
            * savings_factor
            * (1.0 + inflation_shock * 0.5)
            * (2.0 if savings_weeks < 4 else 0.8 if savings_weeks > 20 else 1.0)
        )

        # ── CUT_* ─────────────────────────────────────────────────────
        cut_base = fin_pressure * (1.0 + inflation_shock * 0.3)
        # Low-income quintiles protect food (TÜİK/behavioral science validated)
        food_protection = bp.food_priority
        if q <= 2:
            cut_food = cut_base * (1.0 - food_protection) * 0.4
            cut_transport = cut_base * 0.40
            cut_other = cut_base * 0.35
        elif q == 3:
            cut_food = cut_base * 0.25
            cut_transport = cut_base * 0.35
            cut_other = cut_base * 0.40
        else:
            cut_food = cut_base * 0.15
            cut_transport = cut_base * 0.30
            cut_other = cut_base * 0.55

        # ── SEEK_EXTRA_INCOME ─────────────────────────────────────────
        seek_prob = (
            fin_pressure * 0.35
            * (0.7 if q <= 2 else 1.0)
            * (1.0 - fin_pressure * 0.2)
        )

        # ── HELP_NEIGHBOR ─────────────────────────────────────────────
        help_prob = (
            bp.social_solidarity * 0.4
            * max(0.0, 1.0 - fin_pressure * 1.5)
        )

        # ── ASK_HELP ─────────────────────────────────────────────────
        ask_prob = (
            bp.financial_distress * 0.25
            * fin_pressure
            * (2.0 if lost_job else 1.0)
        )

        # ── STOCKPILE ─────────────────────────────────────────────────
        stockpile_prob = (
            inflation_shock * 0.18
            * (1.0 if savings_weeks > 2 else 0.1)
            * (1.5 if inflation > 1.5 else 0.4)
        )

        # ── NO_CHANGE ─────────────────────────────────────────────────
        no_change_prob = max(0.0, 0.35 - fin_pressure * 0.5 - stress * 0.3)

        # Apply migration feasibility from household constraints
        if agent_state is not None:
            feasibility = migration_feasibility_score(agent_state)
            # Low-trust collapse contexts (Lebanon, Tunisia): families migrate en masse —
            # the 77.8% AB emigration figure includes households with children.
            # Soften the per-child penalty; whole-family emigration is the dominant pattern.
            if bp.institutional_trust < 0.40:
                feasibility = min(1.0, feasibility * 2.0)
            migrate_prob *= feasibility

        raw = {
            "PROTEST":           max(0.0, protest_prob),
            "PLAN_MIGRATE":      max(0.0, migrate_prob),
            "COMPLY":            max(0.0, comply_prob),
            "PROTECT_SAVINGS":   max(0.0, protect_prob),
            "CUT_FOOD":          max(0.0, cut_food),
            "CUT_TRANSPORT":     max(0.0, cut_transport),
            "CUT_OTHER":         max(0.0, cut_other),
            "SEEK_EXTRA_INCOME": max(0.0, seek_prob),
            "HELP_NEIGHBOR":     max(0.0, help_prob),
            "ASK_HELP":          max(0.0, ask_prob),
            "STOCKPILE":         max(0.0, stockpile_prob),
            "NO_CHANGE":         max(0.0, no_change_prob),
        }

        # Pre-scale CUT_FOOD by how much room there is above the caloric floor
        if agent_state is not None:
            max_cut = getattr(agent_state, "max_food_cut_fraction", 1.0)
            if max_cut < 0.5:
                raw["CUT_FOOD"] = raw["CUT_FOOD"] * max_cut * 2

        total = sum(raw.values())
        if total <= 0:
            return {a: 1 / len(raw) for a in raw}
        normalized = {a: v / total for a, v in raw.items()}

        # ── Cognitive bandwidth degradation (Mullainathan & Shafir 2013) ──────
        # Under severe financial stress, agents tunnel-focus and discount future.
        # This shifts probability mass from deliberate (migrate, protect) to
        # immediate/impulsive (cut_food, ask_help) actions.
        if _HAS_COGNITIVE_LOAD:
            try:
                bw = compute_bandwidth(
                    stress=observation.get("stress_level", 0.1),
                    fin_pressure=fin_pressure,
                    savings_weeks=savings_weeks,
                    quintile=q,
                )
                normalized = apply_bandwidth_to_probs(normalized, bw)
            except Exception:
                pass  # graceful fallback if cognitive_load has any issue

        # ── Apply household feasibility AFTER bandwidth (prevents tunnel_focus
        #    from reintroducing actions that are physically impossible) ──────────
        if agent_state is not None:
            feasible = get_feasible_actions(agent_state)
            infeasible_removed = [a for a in normalized if a not in feasible]
            if infeasible_removed:
                for a in infeasible_removed:
                    normalized[a] = 0.0
                # Renormalize after zeroing infeasible actions
                total2 = sum(normalized.values())
                if total2 > 0:
                    normalized = {a: v / total2 for a, v in normalized.items()}
                else:
                    normalized = {a: 1 / len(normalized) for a in normalized}

        return normalized

    def sample_action(self, observation: dict, profile: dict,
                      rng: random.Random,
                      country: str = "TUR") -> tuple[str, str]:
        # Build proxy for household feasibility constraints if profile has household data
        agent_state = None
        if profile and "household_size" in profile:
            monthly_income = profile.get("monthly_income_tl", 22000)
            food_pct = 20.6  # default food spending %
            food_weekly = (monthly_income * food_pct / 100.0) / 4.33
            food_floor = profile.get("food_floor_weekly_tl", 500.0)
            above_floor = food_weekly - food_floor

            class _P:
                pass
            _p = _P()
            _p.household_size = profile.get("household_size", 1)
            _p.n_children = profile.get("n_children", 0)
            _p.n_elderly = profile.get("n_elderly", 0)
            _p.has_health_condition = profile.get("has_health_condition", False)
            _p.housing = profile.get("housing", "own")
            _p.monthly_rent_tl = profile.get("monthly_rent_tl", 0)
            _p.food_floor_weekly_tl = food_floor
            _p.age = profile.get("age", 35)
            _p.education = profile.get("education", "secondary")
            _p.location = profile.get("location", "urban")
            _p.employment = profile.get("employment", "employed_formal")
            _p.savings_tl = observation.get("savings_tl", 0)
            _p.monthly_income_tl = monthly_income
            _p.stress = observation.get("stress_level", 0.2)
            _p.max_food_cut_fraction = max(0.0, above_floor / max(food_weekly, 1.0))
            agent_state = _p

        probs = self.get_action_probabilities(observation, profile, country, agent_state=agent_state)

        # ── TRIBE v2: apply neural emotion deltas to action probabilities ──────
        # This is the closed-loop integration: TRIBE ROI activations now actually
        # shift the probability distribution, not just annotate the reason string.
        tribe_note = ""
        tribe_event_type = "baseline"
        if _HAS_TRIBE_EMOTIONS:
            try:
                event_text = observation.get("event_text", "")
                if event_text:
                    current_em = observation.get("emotional_state", {})
                    trust = profile.get("institutional_trust", 0.5)
                    prior_crises = profile.get("crisis_experience_count", 1)
                    delta = get_event_emotion_delta(
                        event_text, current_em,
                        prior_crisis_count=prior_crises,
                        institutional_trust=trust,
                    )
                    # ← CLOSED LOOP: modulate probs before sampling
                    probs = _apply_tribe_to_probs(probs, delta)

                    tribe_event_type = classify_event(event_text)
                    fear_chg = delta.get("fear", 0)
                    anger_chg = delta.get("anger", 0)
                    hope_chg = delta.get("hope", 0)
                    tribe_note = (
                        f" | TRIBE18[{tribe_event_type}]:"
                        f"Δfear{'+' if fear_chg>=0 else ''}{fear_chg:.2f},"
                        f"Δanger{'+' if anger_chg>=0 else ''}{anger_chg:.2f},"
                        f"Δhope{'+' if hope_chg>=0 else ''}{hope_chg:.2f}"
                    )
            except Exception:
                pass

        # ── Habit modulation (Wood & Neal 2007 — behavioral consistency) ─────────
        # If the same action appeared 2+ times in the last 3 decisions, boost it.
        # This captures path-dependence: agents who have been cutting food keep
        # cutting food; agents who have been complying keep complying.
        habit_note = ""
        recent = observation.get("recent_actions", [])
        if len(recent) >= 2:
            from collections import Counter
            last3 = recent[-3:]
            mc = Counter(last3).most_common(1)
            if mc and mc[0][1] >= 2 and mc[0][0] in probs:
                habit_a = mc[0][0]
                probs = dict(probs)
                probs[habit_a] *= 1.3
                t = sum(probs.values())
                probs = {a: v / t for a, v in probs.items()}
                habit_note = f",habit={habit_a}(x1.3)"

        # Sample from final distribution
        r = rng.random()
        cumulative = 0.0
        chosen = list(probs.keys())[-1]
        for action, weight in probs.items():
            cumulative += weight
            if r <= cumulative:
                chosen = action
                break

        bp = self.get_profile(country, observation.get("income_quintile", 3))

        reason = (
            f"Survey+Cognition [{bp.country} Q{bp.quintile}]: "
            f"trust_belief={bp.institutional_trust:.0%}, "
            f"network_protest={observation.get('neighbor_protest_pct', 0.0):.0%}, "
            f"memory_actions={len(recent)}"
            f"{habit_note}"
            f"{tribe_note}"
        )
        return chosen, reason

    def print_country_summary(self):
        """Print behavioral parameter comparison across loaded countries."""
        print("\n" + "=" * 70)
        print("  BEHAVIORAL PARAMETERS BY COUNTRY (survey-grounded)")
        print("=" * 70)
        for country_code, profiles in self.country_profiles.items():
            total_n = sum(p.n for p in profiles.values())
            avg_protest = sum(p.protest_propensity * p.n for p in profiles.values()) / max(total_n, 1)
            avg_trust = sum(p.institutional_trust * p.n for p in profiles.values()) / max(total_n, 1)
            avg_distress = sum(p.financial_distress * p.n for p in profiles.values()) / max(total_n, 1)
            print(f"  {country_code} (n={total_n:,}): "
                  f"protest={avg_protest:.0%}, "
                  f"trust={avg_trust:.0%}, "
                  f"distress={avg_distress:.0%}")
        print("=" * 70 + "\n")


# Singleton
_MODEL: MultiCountryBehavioralModel | None = None


def get_model() -> MultiCountryBehavioralModel:
    global _MODEL
    if _MODEL is None:
        _MODEL = MultiCountryBehavioralModel()
    return _MODEL
