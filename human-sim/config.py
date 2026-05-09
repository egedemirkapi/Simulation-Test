import os

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "deepseek/deepseek-chat-v3-0324"

MAX_OUTPUT_TOKENS = 180
MAX_TICKS = 30
BUDGET_USD = 15.0

COST_PER_INPUT_TOKEN  = 0.27 / 1_000_000
COST_PER_OUTPUT_TOKEN = 1.10 / 1_000_000

RANDOM_SEED = 42
NUM_CONSTRAINED = 250
NUM_FREE = 250

INCOME_QUINTILES = {
    1: {"label": "en düşük %20", "monthly_income_tl": 8_000,  "weight": 0.20},
    2: {"label": "düşük-orta %20", "monthly_income_tl": 15_000, "weight": 0.20},
    3: {"label": "orta %20",       "monthly_income_tl": 22_000, "weight": 0.20},
    4: {"label": "üst-orta %20",   "monthly_income_tl": 35_000, "weight": 0.20},
    5: {"label": "en yüksek %20",  "monthly_income_tl": 70_000, "weight": 0.20},
}

AGE_DISTRIBUTION = [
    (18, 24, 0.13),
    (25, 34, 0.18),
    (35, 44, 0.17),
    (45, 54, 0.16),
    (55, 64, 0.14),
    (65, 85, 0.22),
]

GENDER_DISTRIBUTION = {"male": 0.50, "female": 0.50}

EDUCATION_LEVELS = [
    ("primary",    0.30),
    ("secondary",  0.25),
    ("university", 0.35),
    ("postgrad",   0.10),
]

URBAN_RURAL = {"urban": 0.77, "rural": 0.23}

EMPLOYMENT_STATUS = [
    ("employed_formal",   0.35),
    ("employed_informal", 0.15),
    ("unemployed",        0.10),
    ("retired",           0.20),
    ("student",           0.10),
    ("homemaker",         0.10),
]

# TÜİK 2023 spending distribution by quintile (% of household budget)
TUIK_SPENDING_GROUND_TRUTH = {
    1: {"food": 36.6, "housing": 29.2, "transport": 8.8,  "furniture": 5.4, "other": 20.0},
    5: {"food": 14.5, "housing": 21.0, "transport": 28.3, "restaurant": 6.9, "other": 29.3},
    "average": {"food": 20.6, "housing": 23.9, "transport": 21.9, "other": 33.6},
}

# TÜİK 2024 life satisfaction (%)
TUIK_HAPPINESS_GROUND_TRUTH = {
    "overall": 49.6,
    "male": 46.9,
    "female": 52.3,
    "married": 52.5,
    "unmarried": 44.0,
    "age_25_34": 51.0,
    "age_45_54": 46.5,
    "age_65_plus": 54.1,
}

TUIK_PROBLEMS_GROUND_TRUTH = {
    "cost_of_living": 29.2,
    "education": 15.7,
    "poverty": 14.0,
}

TUIK_HAPPINESS_SOURCES_GROUND_TRUTH = {
    "health": 68.3,
    "love": 14.4,
    "success": 8.9,
    "money": 6.4,
    "work": 1.8,
}

# Tversky & Kahneman 1992
PROSPECT_THEORY = {
    "alpha": 0.88,
    "beta": 0.88,
    "lambda": 2.25,
    "gamma": 0.61,
    "delta": 0.69,
}

# ── HOUSEHOLD DEMOGRAPHICS ────────────────────────────────────────────────────
# TÜİK 2023: Turkish household size distribution
HOUSEHOLD_SIZE_DISTRIBUTION = [
    (1, 0.18),  # single
    (2, 0.22),  # couple or single parent
    (3, 0.20),  # couple + 1 child
    (4, 0.22),  # couple + 2 children (modal)
    (5, 0.10),  # larger family
    (6, 0.05),
    (7, 0.03),
]

# Expected n_children given household_size (approximate, from NUTS data)
CHILDREN_BY_HOUSEHOLD = {1: 0.0, 2: 0.4, 3: 1.0, 4: 1.8, 5: 2.3, 6: 2.8, 7: 3.2}

# Subsistence food floor per person per week (Turkey 2024 prices, ~2,000 kcal/day)
SUBSISTENCE_FLOOR_TL_PER_PERSON_WEEK = 500

# Working-age disability / chronic illness prevalence (TÜİK SGK 2023)
HEALTH_CONDITION_PREVALENCE = 0.14

# Housing tenure distribution (TÜİK 2023)
HOUSING_TENURE = [
    ("own",    0.58),
    ("rent",   0.32),
    ("family", 0.10),  # living in family home rent-free
]

CRISIS_EVENTS = {
    1:  "Enflasyon %50'ye yükseldi haberi çıktı. Marketlerde henüz büyük değişiklik yok.",
    3:  "TL dolar karşısında %15 değer kaybetti. Döviz büroları önünde kuyruklar oluştu.",
    5:  "Temel gıda fiyatları %30 arttı. Ekmek, süt, yağ belirgin şekilde pahalandı.",
    8:  "İşten çıkarmalar başladı. Özellikle küçük işletmeler personel azaltıyor.",
    10: "Konut kiraları %40 arttı. Kiracılar ödeme güçlüğü çekmeye başladı.",
    13: "Hükümet 'ekonomik tedbirler paketi' açıkladı. Asgari ücrete %25 zam.",
    15: "Mahallede birçok dükkan kapandı. Komşularınız tasarrufa geçtiğini söylüyor.",
    18: "Enflasyon %80'e ulaştı. Maaşlar eridi. Tasarrufların gerçek değeri yarıya düştü.",
    20: "Bazı şehirlerde protesto yürüyüşleri başladı.",
    23: "Uluslararası yardım kuruluşları Türkiye ekonomisini 'kriz' olarak tanımladı.",
    25: "Komşularınızın bir kısmı başka şehre veya yurt dışına taşınmayı düşünüyor.",
    28: "Hükümet yeni kemer sıkma tedbirleri açıkladı. Kamu harcamaları kısılıyor.",
    30: "Kriz 30. haftasında. Enflasyon %85, işsizlik %20'ye yakın.",
}
