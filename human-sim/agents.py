import json
import re
import random
import requests
from typing import Optional

import config
from circuits import build_decision_tree
from environment import VALID_ACTIONS
from config import (
    AGE_DISTRIBUTION, GENDER_DISTRIBUTION, EDUCATION_LEVELS,
    URBAN_RURAL, EMPLOYMENT_STATUS, INCOME_QUINTILES, RANDOM_SEED,
    HOUSEHOLD_SIZE_DISTRIBUTION, CHILDREN_BY_HOUSEHOLD,
    HEALTH_CONDITION_PREVALENCE, HOUSING_TENURE,
    SUBSISTENCE_FLOOR_TL_PER_PERSON_WEEK,
)

_ACTION_LIST = ", ".join(sorted(VALID_ACTIONS))

_OUTPUT_FORMAT = (
    "Tam olarak bu formatta yanıt ver:\n"
    "STEP: <hangi adım tetiklendi, 1-5>\n"
    "ACTION: <eylem adı>\n"
    "REASON: <bir cümle Türkçe açıklama>"
)


def _weighted_choice(items_weights: list, rng: random.Random):
    total = sum(w for _, w in items_weights)
    r = rng.uniform(0, total)
    cum = 0.0
    for item, w in items_weights:
        cum += w
        if r <= cum:
            return item
    return items_weights[-1][0]


def generate_profile(agent_id: str, quintile: int, rng: random.Random) -> dict:
    age_bracket = _weighted_choice(
        [(bracket, w) for (*bracket, w) in AGE_DISTRIBUTION], rng
    )
    age = rng.randint(age_bracket[0], age_bracket[1])
    gender = _weighted_choice(list(GENDER_DISTRIBUTION.items()), rng)
    education = _weighted_choice(EDUCATION_LEVELS, rng)
    location = _weighted_choice(list(URBAN_RURAL.items()), rng)
    employment = _weighted_choice(EMPLOYMENT_STATUS, rng)

    # OCEAN baselines grounded in cross-national personality research:
    # - Openness correlates positively with education (Schmitt et al. 2007; Gurven et al. 2013)
    # - Conscientiousness higher in formal employment, lower in precarity (Judge et al. 1999)
    # - Neuroticism higher in lower-income quintiles under chronic stress (Sutin et al. 2011)
    # - Agreeableness and Extraversion are relatively stable across SES
    edu_open_bonus   = {"primary": -0.4, "secondary": 0.0, "university": 0.3, "postgrad": 0.6}.get(education, 0.0)
    emp_consc_bonus  = {"employed_formal": 0.3, "employed_informal": 0.0,
                        "unemployed": -0.3, "retired": 0.1, "student": 0.0, "homemaker": -0.1}.get(employment, 0.0)
    q_neuro_penalty  = (5 - quintile) * 0.12   # Q1 = +0.48, Q5 = 0
    ocean = {
        "openness":          round(max(1, min(5, rng.gauss(3.1 + edu_open_bonus,  0.6))), 1),
        "conscientiousness": round(max(1, min(5, rng.gauss(3.2 + emp_consc_bonus, 0.6))), 1),
        "extraversion":      round(max(1, min(5, rng.gauss(3.1,                   0.7))), 1),
        "agreeableness":     round(max(1, min(5, rng.gauss(3.3,                   0.6))), 1),
        "neuroticism":       round(max(1, min(5, rng.gauss(2.8 + q_neuro_penalty, 0.6))), 1),
    }

    granovetter_threshold = round(rng.uniform(0.0, 1.0), 2)

    crisis_count = 0
    if age >= 30:
        crisis_count += 1   # 2001 krizi
    if age >= 18:
        crisis_count += 1   # 2022 enflasyon
    if rng.random() < 0.15:
        crisis_count += 1

    base_trust = rng.uniform(0.3, 0.8)
    trust = max(0.1, base_trust - crisis_count * 0.1)

    lambda_base = 2.25
    if quintile <= 2:
        lambda_base += rng.uniform(0.2, 0.8)
    if crisis_count >= 2:
        lambda_base += rng.uniform(0.1, 0.5)
    loss_aversion = round(min(4.0, lambda_base), 2)

    # ── Household composition ──────────────────────────────────────
    household_size = _weighted_choice(HOUSEHOLD_SIZE_DISTRIBUTION, rng)
    mean_children = CHILDREN_BY_HOUSEHOLD.get(household_size, 0.0)
    n_children = max(0, min(4, round(rng.gauss(mean_children, 0.4))))
    n_elderly = 1 if (household_size >= 4 and rng.random() < 0.15) else 0
    has_health_condition = rng.random() < HEALTH_CONDITION_PREVALENCE
    housing = _weighted_choice(HOUSING_TENURE, rng)
    monthly_income = INCOME_QUINTILES[quintile]["monthly_income_tl"]
    monthly_rent_tl = (
        round(monthly_income * rng.uniform(0.28, 0.42)) if housing == "rent" else 0
    )
    food_floor_weekly_tl = household_size * SUBSISTENCE_FLOOR_TL_PER_PERSON_WEEK

    return {
        "agent_id": agent_id,
        "age": age,
        "gender": gender,
        "education": education,
        "location": location,
        "employment": employment,
        "income_quintile": quintile,
        "monthly_income_tl": monthly_income,
        "ocean": ocean,
        "granovetter_threshold": granovetter_threshold,
        "crisis_experience_count": crisis_count,
        "institutional_trust": round(trust, 2),
        "loss_aversion_lambda": loss_aversion,
        # Household
        "household_size": household_size,
        "n_children": n_children,
        "n_elderly": n_elderly,
        "has_health_condition": has_health_condition,
        "housing": housing,
        "monthly_rent_tl": monthly_rent_tl,
        "food_floor_weekly_tl": food_floor_weekly_tl,
    }


def _profile_to_turkish(p: dict) -> str:
    gender_tr = "erkek" if p["gender"] == "male" else "kadın"
    loc_tr = "şehirde" if p["location"] == "urban" else "kırsal bölgede"

    emp_map = {
        "employed_formal": "kayıtlı çalışan",
        "employed_informal": "kayıt dışı çalışan",
        "unemployed": "işsiz",
        "retired": "emekli",
        "student": "öğrenci",
        "homemaker": "ev hanımı/ev erkeği",
    }
    emp_tr = emp_map.get(p["employment"], p["employment"])

    edu_map = {
        "primary": "ilkokul mezunu",
        "secondary": "lise mezunu",
        "university": "üniversite mezunu",
        "postgrad": "yüksek lisans/doktora",
    }
    edu_tr = edu_map.get(p["education"], p["education"])

    crisis_text = ""
    if p["crisis_experience_count"] >= 2:
        crisis_text = " 2001 ekonomik krizini ve 2022 enflasyon krizini yaşadın, bu deneyimler seni temkinli yaptı."
    elif p["crisis_experience_count"] == 1:
        crisis_text = " Daha önce bir ekonomik kriz yaşadın, bu deneyim kararlarını etkiliyor."

    ocean = p["ocean"]
    personality_traits = []
    if ocean["neuroticism"] >= 3.5:
        personality_traits.append("endişeye yatkın")
    if ocean["neuroticism"] <= 2.0:
        personality_traits.append("sakin ve soğukkanlı")
    if ocean["agreeableness"] >= 3.5:
        personality_traits.append("yardımsever ve uyumlu")
    if ocean["agreeableness"] <= 2.0:
        personality_traits.append("bağımsız ve inatçı")
    if ocean["conscientiousness"] >= 3.5:
        personality_traits.append("düzenli ve kurallara uyan")
    if ocean["extraversion"] >= 3.5:
        personality_traits.append("sosyal ve dışa dönük")
    if ocean["extraversion"] <= 2.0:
        personality_traits.append("içe dönük")
    if ocean["openness"] >= 3.5:
        personality_traits.append("yeniliklere açık")

    personality_str = ", ".join(personality_traits) if personality_traits else "dengeli bir kişilik"

    return (
        f"Sen {p['age']} yaşında, {gender_tr}, {loc_tr} yaşayan bir Türk vatandaşısın. "
        f"{edu_tr}sun ve şu an {emp_tr}sın. "
        f"Aylık gelirin {p['monthly_income_tl']:,} TL (gelir dilimi: {p['income_quintile']}/5). "
        f"Kişiliğin: {personality_str}. "
        f"Kayıp korkun güçlü, 1000 TL kaybetmek sana {int(p['loss_aversion_lambda'] * 1000):,} TL "
        f"kazanamamak kadar ağır geliyor (lambda={p['loss_aversion_lambda']})."
        f"{crisis_text} "
        f"Kurumsal güvenin: {p['institutional_trust']:.0%}. "
        f"Kolektif eylem eşiğin: komşularının %{int(p['granovetter_threshold']*100)}'i harekete geçerse sen de katılırsın."
    )


_EMOTION_GUIDANCE = """
DUYGUSAL DURUM REHBERİ (gözlemdeki emotional_state değerlerini kullan):
  fear > 0.60   → hayatta kalma modu: PROTECT_SAVINGS veya CUT_* eylemlerini tercih et
  anger > 0.60  VE neighbor_protest_pct eşiği aşıldıysa → PROTEST kararı meşrudur
  hope > 0.50   VE gov_aid_active → COMPLY mantıklıdır, güven hâlâ aktif
  desperation > 0.70 → çıkış ara: PLAN_MIGRATE veya PROTEST
  Duygular KARAR PROSEDÜRܒnün koşullarıyla birlikte değerlendirilir. Duygu tek başına kural değil, sinyaldir."""


def _build_constrained_system(profile: dict) -> str:
    profile_text = _profile_to_turkish(profile)
    decision_tree = build_decision_tree(profile)
    return f"""Sen bir Türk vatandaşı olarak ekonomik kriz simülasyonundasın.
Davranışların bilimsel parametrelerle KISITLANMIŞTIR. Kuralları HARFI HARFINE uygula.

KİŞİSEL PROFİLİN:
{profile_text}

{decision_tree}
{_EMOTION_GUIDANCE}

Mevcut eylemler: {_ACTION_LIST}

{_OUTPUT_FORMAT}
""".strip()


def _build_free_system(profile: dict) -> str:
    return f"""Sen Türkiye'de yaşayan bir vatandaşsın. Ülkede ekonomik kriz yaşanıyor.
Her hafta durumu değerlendir ve ne yapacağına karar ver.
Doğal hissettiğin şekilde davran.

Mevcut eylemler: {_ACTION_LIST}

SADECE eylem adı ve kısa bir gerekçeyle yanıt ver, tam olarak bu formatta:
ACTION: <eylem>
REASON: <bir cümle Türkçe açıklama>
""".strip()


class BaseAgent:
    def __init__(self, agent_id: str, system_prompt: str, profile: Optional[dict] = None):
        self.agent_id = agent_id
        self.system_prompt = system_prompt
        self.profile = profile or {}
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    def query(self, observation: dict) -> tuple[str, str, int, int]:
        user_msg = (
            "Bu haftaki durum:\n"
            + json.dumps(observation, indent=2, ensure_ascii=False)
            + "\n\nBu hafta ne yapıyorsun?"
        )

        payload = {
            "model": config.MODEL,
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {"role": "user",   "content": user_msg},
            ],
            "max_tokens": config.MAX_OUTPUT_TOKENS,
            "temperature": 0.5,
        }

        headers = {
            "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/human-sim",
            "X-Title": "Human Behavioral Connectome Simulation",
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
            return "NO_CHANGE", f"API error: {exc}", 0, 0

    @staticmethod
    def _parse_response(text: str) -> tuple[str, str]:
        action = "NO_CHANGE"
        reason = text[:200]

        action_match = re.search(r"ACTION\s*:\s*([A-Z_]+)", text, re.IGNORECASE)
        reason_match = re.search(r"REASON\s*:\s*(.+)", text, re.IGNORECASE | re.DOTALL)

        if action_match:
            candidate = action_match.group(1).strip().upper()
            if candidate in VALID_ACTIONS:
                action = candidate

        if reason_match:
            reason = reason_match.group(1).strip()[:300]

        if action == "NO_CHANGE" and "ACTION" not in text.upper():
            for word in text.upper().split():
                clean = re.sub(r"[^A-Z_]", "", word)
                if clean in VALID_ACTIONS and clean != "NO_CHANGE":
                    action = clean
                    break

        return action, reason


class ConstrainedAgent(BaseAgent):
    def __init__(self, agent_id: str, quintile: int, rng: random.Random):
        self.profile_data = generate_profile(agent_id, quintile, rng)
        system = _build_constrained_system(self.profile_data)
        super().__init__(agent_id, system, self.profile_data)
        self.group = "constrained"


class FreeAgent(BaseAgent):
    def __init__(self, agent_id: str, quintile: int, rng: random.Random):
        self.profile_data = generate_profile(agent_id, quintile, rng)
        system = _build_free_system(self.profile_data)
        super().__init__(agent_id, system, self.profile_data)
        self.group = "free"


class SurveyAgent:
    """
    Behaviorally-grounded agent driven by real survey data + cognitive layer.

    Decision pipeline:
      1. Survey base probabilities (WVS / Afrobarometer — real respondents)
      2. Network cascade (Granovetter + Kramer contagion)
      3. Memory modulation (habit formation — Wood & Neal 2007)
      4. Bayesian belief update (trust revision — Epstein 2014)

    No LLM. Runs instantly. Zero API cost.
    """

    def __init__(self, agent_id: str, quintile: int, rng: random.Random,
                 group: str = "survey", country: str = "TUR"):
        from behavioral_model import get_model
        from agent_cognition import ActionMemory, BeliefState
        self.agent_id = agent_id
        self.group = group
        self.country = country
        self.rng = rng
        self.profile_data = generate_profile(agent_id, quintile, rng)
        self.profile = self.profile_data
        self._model = get_model()
        self._memory = ActionMemory()
        self._belief = BeliefState(
            trust=self.profile_data.get("institutional_trust", 0.5)
        )
        self._prev_savings = None
        self._prev_stress = None
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    def query(self, observation: dict) -> tuple[str, str, int, int]:
        from agent_cognition import (
            apply_memory_to_probs, apply_network_to_probs,
            compute_network_signal, get_trust_from_belief
        )

        # Update Bayesian belief about government
        self._belief.update(
            gov_aid_active=observation.get("gov_aid_active", False),
            gov_aid_amount=observation.get("gov_aid_amount_tl", 0),
            inflation=observation.get("inflation_multiplier", 1.0),
            tick=observation.get("tick", 1),
        )

        # Use belief-revised trust instead of static profile trust
        obs_with_belief = dict(observation)
        obs_with_belief["_belief_trust"] = get_trust_from_belief(self._belief)

        # 1. Base probabilities from survey data (with household constraints)
        # Build a lightweight proxy so get_action_probabilities can apply
        # feasibility filters (food floor, health constraints, etc.)
        food_pct = observation.get("spending_pct", {}).get("food", 20.6)
        monthly_income = self.profile_data.get("monthly_income_tl", 22000)
        food_weekly = (monthly_income * food_pct / 100.0) / 4.33
        food_floor = self.profile_data.get("food_floor_weekly_tl", 500.0)
        above_floor = food_weekly - food_floor

        class _Proxy:
            pass

        _proxy = _Proxy()
        _proxy.household_size = self.profile_data.get("household_size", 1)
        _proxy.n_children = self.profile_data.get("n_children", 0)
        _proxy.n_elderly = self.profile_data.get("n_elderly", 0)
        _proxy.has_health_condition = self.profile_data.get("has_health_condition", False)
        _proxy.housing = self.profile_data.get("housing", "own")
        _proxy.monthly_rent_tl = self.profile_data.get("monthly_rent_tl", 0)
        _proxy.food_floor_weekly_tl = food_floor
        _proxy.age = self.profile_data.get("age", 35)
        _proxy.education = self.profile_data.get("education", "secondary")
        _proxy.location = self.profile_data.get("location", "urban")
        _proxy.employment = self.profile_data.get("employment", "employed_formal")
        _proxy.savings_tl = observation.get("savings_tl", 0)
        _proxy.monthly_income_tl = monthly_income
        _proxy.stress = observation.get("stress_level", 0.2)
        _proxy.max_food_cut_fraction = max(0.0, above_floor / max(food_weekly, 1.0))

        probs = self._model.get_action_probabilities(
            obs_with_belief, self.profile_data, country=self.country,
            agent_state=_proxy
        )

        # 1.5. TRIBE emotional grounding — apply emotion deltas from event text.
        # The event text is stored as "crisis_event" by environment.py.
        # This is the same closed-loop integration used in sample_action() but
        # wired into SurveyAgent's pipeline so the WhatsApp tax / port explosion
        # etc. actually shift individual probability distributions.
        try:
            from tribe_emotions import get_event_emotion_delta
            from behavioral_model import _apply_tribe_to_probs
            event_text = (observation.get("event_text", "")
                          or observation.get("crisis_event", ""))
            if event_text:
                current_em = observation.get("emotional_state", {})
                trust = self.profile_data.get("institutional_trust", 0.5)
                prior_crises = self.profile_data.get("crisis_experience_count", 1)
                delta = get_event_emotion_delta(
                    event_text, current_em,
                    prior_crisis_count=prior_crises,
                    institutional_trust=trust,
                )
                probs = _apply_tribe_to_probs(probs, delta)
        except Exception:
            pass

        # 2. Network cascade (Granovetter + social contagion)
        signal = compute_network_signal(observation)
        probs = apply_network_to_probs(
            probs, signal,
            granovetter_threshold=self.profile_data.get("granovetter_threshold", 0.5)
        )

        # 3. Memory modulation (habit formation)
        probs = apply_memory_to_probs(probs, self._memory)

        # Sample action
        r = self.rng.random()
        cumulative = 0.0
        action = list(probs.keys())[-1]
        for a, w in probs.items():
            cumulative += w
            if r <= cumulative:
                action = a
                break

        # Record outcome for next tick's memory
        if self._prev_savings is not None:
            savings_delta = observation.get("savings_tl", 0) - self._prev_savings
            stress_delta = observation.get("stress_level", 0) - self._prev_stress
            self._memory.record(
                self._memory.last_action(), savings_delta, stress_delta
            )

        self._prev_savings = observation.get("savings_tl", 0)
        self._prev_stress = observation.get("stress_level", 0)

        q = observation.get("income_quintile", 3)
        reason = (
            f"Survey+Cognition [{self.country} Q{q}]: "
            f"trust_belief={self._belief.trust:.0%}, "
            f"network_protest={signal.protest_signal:.0%}, "
            f"memory_actions={len(self._memory.history)}"
        )
        return action, reason, 0, 0


# Keep old name as alias for backward compat
WVSAgent = SurveyAgent
