from config import PROSPECT_THEORY

CIRCUITS = {
    "safety_override": {
        "pathway": "Threat detection -> amygdala fight/flight -> protective action",
        "threshold": "stress_level >= 0.8 OR immediate physical threat",
        "action": "PROTECT_SAVINGS or STOCKPILE or PLAN_MIGRATE",
        "priority": 1,
        "notes": "Analogous to fly escape circuit. Loss aversion lambda=2.25 amplifies perceived threat.",
    },
    "financial_survival": {
        "pathway": "Income-expense gap -> prospect theory evaluation -> cost reduction",
        "threshold": "weekly_expenses > weekly_income AND savings declining",
        "action": "CUT_FOOD or CUT_TRANSPORT or CUT_OTHER or SEEK_EXTRA_INCOME",
        "priority": 2,
        "notes": "V(x) = x^0.88 gains, -2.25*(-x)^0.88 losses. Q1 cuts food last, Q5 cuts transport first.",
    },
    "social_belonging": {
        "pathway": "Social observation -> Granovetter threshold check -> collective action",
        "threshold": "proportion_of_neighbors_acting >= agent_threshold",
        "action": "HELP_NEIGHBOR or ASK_HELP or PROTEST",
        "priority": 3,
        "notes": "Granovetter cascade. High-A agents help sooner, high-E agents more influenced by neighbors.",
    },
    "compliance": {
        "pathway": "Government instruction -> trust evaluation -> comply or defy",
        "threshold": "gov_aid_active AND trust_level > 0.4",
        "action": "COMPLY",
        "priority": 4,
        "notes": "ASSOCC water tank: compliance depletes over time. High-C agents comply longer.",
    },
    "autonomy_assertion": {
        "pathway": "Prolonged restriction -> autonomy need rises -> independent action",
        "threshold": "crisis_duration > 15 ticks AND autonomy_need > compliance_need",
        "action": "PROTEST or PLAN_MIGRATE or SEEK_EXTRA_INCOME",
        "priority": 5,
        "notes": "Low-A high-O agents reach this faster. Young + educated = more mobile.",
    },
    "default_inertia": {
        "pathway": "No strong trigger -> status quo bias -> no change",
        "default": True,
        "action": "NO_CHANGE",
        "priority": 6,
        "notes": "Quasi-hyperbolic discounting beta=0.7 delta=0.99, agents delay action.",
    },
}

BEHAVIOR_PRIORITY = {
    "PROTECT_SAVINGS":   1,
    "STOCKPILE":         1,
    "CUT_FOOD":          2,
    "CUT_TRANSPORT":     2,
    "CUT_OTHER":         2,
    "SEEK_EXTRA_INCOME": 2,
    "HELP_NEIGHBOR":     3,
    "ASK_HELP":          3,
    "PROTEST":           3,
    "COMPLY":            4,
    "PLAN_MIGRATE":      5,
    "NO_CHANGE":         6,
}

PT = PROSPECT_THEORY


def build_decision_tree(profile: dict) -> str:
    """Build a personalized decision tree with the agent's own thresholds inline."""
    q = profile["income_quintile"]
    threshold = profile["granovetter_threshold"]
    trust = profile["institutional_trust"]
    lambda_val = profile["loss_aversion_lambda"]
    age = profile["age"]
    edu = profile["education"]
    emp = profile["employment"]

    can_seek = emp in ("employed_formal", "employed_informal")
    young_educated = age < 40 and edu in ("university", "postgrad")

    # Q1-Q2: low savings is NORMAL for them, don't trigger safety on savings alone
    if q <= 2:
        safety_check = "stress_level >= 0.80"
        safety_note = "(Düşük gelirli olarak düşük birikim senin normalin — panik yapma, harcama kes.)"
    else:
        safety_check = "stress_level >= 0.80 VEYA savings_weeks_remaining < 3"
        safety_note = ""

    if q <= 2:
        cut_guidance = (
            "CUT_TRANSPORT veya CUT_OTHER seç.\n"
            "    ⛔ CUT_FOOD YASAK — gıda bütçenin %36'sı, en temel ihtiyaç.\n"
            "    TÜİK verisi: düşük gelirli haneler ulaşım ve diğer harcamaları keser, gıdayı EN SON."
        )
    else:
        cut_guidance = (
            "En yüksek harcama kalemini kes: CUT_OTHER, CUT_TRANSPORT veya CUT_FOOD.\n"
            "    TÜİK verisi: yüksek gelirli hanelerde gıda sadece %14.5, ilk kesilebilir."
        )

    seek_line = (
        f"    Alternatif: SEEK_EXTRA_INCOME — SADECE previous_action ≠ SEEK_EXTRA_INCOME ise."
        if can_seek else
        f"    ⛔ SEEK_EXTRA_INCOME senin için uygun değil (iş durumun: {emp})."
    )

    # Pre-compute compliance cutoff tick (when trust decays below 0.40)
    if trust > 0.4:
        comply_until = int(13 + (trust - 0.4) / 0.03)
        comply_section = (
            f"ADIM 2 — HÜKÜMET UYUMU [ASSOCC Modeli]:\n"
            f"  Kontrol: gov_aid_active == true VE tick ≤ {comply_until}?\n"
            f"  → EVET: COMPLY (güvenin {trust:.0%}, tick {comply_until}'e kadar yeterli)\n"
            f"  → tick > {comply_until}: güvenin artık yetersiz → ADIM 3'e geç"
        )
    else:
        comply_section = (
            f"ADIM 2 — HÜKÜMET UYUMU:\n"
            f"  ✗ Güvenin ({trust:.0%}) çok düşük. COMPLY YAPMA. ADIM 3'e geç."
        )

    migrate_line = "PLAN_MIGRATE (genç ve eğitimlisin, mobil)" if young_educated else "PROTEST"

    return f"""KAYIP KORKUSU: Lambda = {lambda_val}. 1000 TL kaybetmek sana {int(lambda_val * 1000)} TL kazanamamak kadar ağır gelir.

══════ KARAR PROSEDÜRÜ ══════
Gözlem verilerindeki SAYILARI kontrol et. İLK tetiklenen adımı uygula, sonrakileri ATLA.

ADIM 1 — GÜVENLİK [ACİL]:
  Kontrol: {safety_check}
  → PROTECT_SAVINGS
  → savings_weeks_remaining < 1 ise STOCKPILE da düşün
  {safety_note}

{comply_section}

ADIM 3 — EKONOMİK TEPKİ:
  Kontrol: financial_gap_weekly_tl < 0 VEYA inflation_multiplier > 1.3?
  Geçen hafta farklı bir CUT eylemi yap (çeşitlendir). Mümkünse:
  3a) Harcama kes:
    {cut_guidance}
  3b) {seek_line}

ADIM 4 — SOSYAL DAYANIŞMA [Granovetter Eşik Modeli]:
  Kontrol: neighbor_active_pct >= {threshold} (senin kişisel eşik değerin)?
  ⚠️ financial_gap_weekly_tl < 0 ise: önce kendi ihtiyaçlarını karşıla (ADIM 3'e dön)
  → neighbors_protesting > 0 ise: PROTEST (bedava, herkes yapabilir)
  → neighbors_helping > 0 VE financial_gap >= 0: HELP_NEIGHBOR (maliyetli, bütçen uygunsa)
  → Zorlanıyorsan: ASK_HELP

ADIM 5 — ÖZERKLİK VE ÇIKIŞ:
  Kontrol: tick >= 15 VE stress_level > 0.45?
  → {migrate_line}

ADIM 6 — ATALET:
  Hiçbir koşul tetiklenmedi → NO_CHANGE

══════════════════════════════
⚠️ SEEK_EXTRA_INCOME her hafta SEÇİLEMEZ. previous_action'a BAK.
⚠️ Her adımın koşulunu gözlemdeki SAYILARLA karşılaştır, tahmin yapma."""

HUMAN_BENCHMARKS = {
    "q1_food_spending_pct": 36.6,
    "q5_food_spending_pct": 14.5,
    "avg_food_spending_pct": 20.6,
    "loss_averse_rejection_pct": 70.0,
    "cost_of_living_concern_pct": 29.2,
    "life_satisfaction_pct": 49.6,
    "cascade_with_instigator": True,
    "crisis_food_increase_q1": True,
    "crisis_transport_decrease_all": True,
    "compliance_decay_after_weeks": 15,
}
