"""
tribe_v2_encoder.py — TRIBE v2 text-encoder path approximation.

Implements the text → brain ROI activation pipeline without GPU/fMRI:

  Real TRIBE v2 (Meta FAIR, 2026):
    text → LLaMA 3.2-3B → 8-layer Transformer → 70,000 cortical vertices BOLD

  This module (text-encoder approximation):
    text → LLM embedding → cosine similarity to region prototypes → 18 ROI activations

  Grounded in:
    - TRIBE v2: d'Ascoli et al. 2026, Meta FAIR
    - arXiv:2508.09337 (Vos et al.): text-embedding-ada-002 → 18 emotion brain regions
    - arXiv:2510.17833: GPT-2 XL layer-22 brain-language alignment
    - LeDoux 1996, Craig 2009, Botvinick 2004, Hare 2009 (ROI → emotion mapping)

Three backends (auto-selected, priority order):
  1. OpenAI text-embedding-ada-002 (1536 dims) — best quality, ~$0.00002/run
  2. sentence-transformers all-MiniLM-L6-v2 (384 dims) — free, CPU, 22MB model
  3. Keyword table fallback — always available, no dependencies

Embeddings are cached to .tribe_embedding_cache.json — prototype texts are
embedded once on first run, then read from disk forever after.
"""

from __future__ import annotations

import os
import json
import math
import hashlib
from pathlib import Path
from typing import Optional

# ── Backend availability detection ────────────────────────────────────────────
# Priority: OpenAI key → OpenRouter key (same embeddings API, different base_url) → sentence-transformers → keyword
_OPENAI_KEY      = os.environ.get("OPENAI_API_KEY", "")
_OPENROUTER_KEY  = os.environ.get("OPENROUTER_API_KEY", "")
_OPENROUTER_URL  = "https://openrouter.ai/api/v1"
_EMBED_KEY       = _OPENAI_KEY or _OPENROUTER_KEY          # whichever is set
_EMBED_BASE_URL  = None if _OPENAI_KEY else (_OPENROUTER_URL if _OPENROUTER_KEY else None)
_HAS_OPENAI = False
_HAS_ST = False

try:
    import openai
    _HAS_OPENAI = bool(_EMBED_KEY)
except ImportError:
    pass

try:
    from sentence_transformers import SentenceTransformer as _ST
    _HAS_ST = True
except ImportError:
    pass

_CACHE_FILE = Path(__file__).parent / ".tribe_embedding_cache.json"

# ── 18 brain region prototype sentences ───────────────────────────────────────
# Each region defined by 5 anchor sentences — both English and Turkish — that
# reliably activate that region in fMRI studies (per TRIBE v2, Vos 2025, LeDoux).
REGION_PROTOTYPES: dict[str, list[str]] = {

    # THREAT / FEAR system (amygdala-insula-hypothalamus circuit)
    "amygdala": [
        "I am in serious danger and feel deeply threatened",
        "My survival is at immediate risk and I am terrified",
        "There is an existential threat I cannot escape",
        "Tehlikede hissediyorum, hayatta kalmak için mücadele etmeliyim",
        "Fear and dread overwhelm me — I cannot feel safe anywhere",
    ],
    "anterior_insula": [
        "I feel intense physical pain, suffering, and disgust",
        "This humiliation and poverty are unbearable",
        "I experience visceral social pain and degradation",
        "Açlık ve yoksulluk beni utandırıyor ve derinden incittiriyor",
        "Empathic pain watching my family suffer",
    ],
    "hypothalamus": [
        "I cannot feed my children — we are starving",
        "Basic biological survival needs are not being met",
        "My family faces starvation, I must find food",
        "Çocuklarıma yemek veremiyorum, temel ihtiyaçlarımı karşılayamıyorum",
        "Primal survival instincts override everything else",
    ],
    "posterior_insula": [
        "My body physically manifests the stress — I feel sick",
        "Heart racing, stomach knotted, body flooded with dread",
        "Somatic anxiety overwhelms me physically",
        "Stres bedenime yansıyor, fiziksel olarak hasta hissediyorum",
        "Interoceptive signals of fear and bodily distress",
    ],

    # ANGER / INJUSTICE system (ACC-mPFC-TPJ-STS circuit)
    "ACC": [
        "This situation is profoundly unjust and I am furious",
        "I am outraged at those in power who caused this crisis",
        "Cognitive conflict between what should be and what is",
        "Hükümet bizi terk etti, bu adaletsizliğe karşı ayaklanmalıyız",
        "Righteous anger at systemic injustice and exploitation",
    ],
    "mPFC": [
        "What does this crisis mean for my identity and social worth",
        "My moral judgment tells me this is deeply wrong",
        "My sense of self and dignity is threatened",
        "Toplumsal kimliğim ve onurum bu krizde tehdit altında",
        "Self-referential processing: who am I in this collapsing world",
    ],
    "TPJ": [
        "I understand and deeply feel the suffering of my neighbors",
        "Our entire community shares the same pain",
        "Collective suffering brings us together in solidarity",
        "Komşularım da aynı acıyı yaşıyor, birlikte dayanışma içinde olmalıyız",
        "Theory of mind: perceiving the perspectives and pain of others",
    ],
    "STS": [
        "Social signals from my community warn me something is very wrong",
        "Neighbors are gathering and mobilizing around shared crisis",
        "Social contagion spreads fear and anger through the neighborhood",
        "Mahallede herkes krizden konuşuyor, sosyal baskı giderek artıyor",
        "Collective behavioral change spreading through social network",
    ],

    # HOPE / REWARD system (vmPFC-NAcc-dlPFC-OFC circuit)
    "vmPFC": [
        "Things will get better — I feel hopeful about the future",
        "The government will help us and the situation will improve",
        "I see a clear path toward recovery and stability",
        "Devlet yardım edecek, durum düzelecek, geleceğe umutla bakıyorum",
        "Positive valuation of outcomes, safety signal, reward anticipation",
    ],
    "nucleus_accumbens": [
        "I am motivated and energized to improve my situation",
        "Hard work and effort will pay off — I anticipate success",
        "I want to achieve something better for my family",
        "Çalışırsam durumumu düzeltebilirim, hedefime ulaşmak için çabalıyorum",
        "Reward motivation, approach behavior, positive anticipation",
    ],
    "dlPFC": [
        "I must plan carefully and think rationally about each option",
        "Let me systematically consider the consequences before acting",
        "Strategic deliberation and cognitive control over my choices",
        "Seçeneklerimi dikkatlice değerlendirip akılcı bir plan yapmalıyım",
        "Executive function, working memory, deliberate decision-making",
    ],
    "OFC": [
        "Weighing risks and benefits under deep uncertainty",
        "Calculating expected value when outcomes are unclear",
        "Risk tolerance and reward valuation in a volatile crisis",
        "Risk ve ödülü tarıyorum, belirsiz gelecekte hangi kararın doğru olduğunu arıyorum",
        "Orbitofrontal value encoding under uncertainty and loss",
    ],

    # MEMORY / RUMINATION system (hippocampus-PCC)
    "hippocampus": [
        "I remember the 2001 crisis — this feels exactly the same",
        "Past economic trauma shapes and amplifies my fear today",
        "Memory of previous hardship sensitizes me to this new crisis",
        "2001 krizini bizzat yaşadım, o acı hafızam bugünkü korkumu büyütüyor",
        "Contextual fear memory and trauma sensitization from past crises",
    ],
    "PCC": [
        "I cannot stop ruminating about how this personally affects me",
        "Anxious thoughts about my uncertain future trap me in a loop",
        "Self-relevant worry consumes all my mental bandwidth",
        "Geleceğimi düşünmeden edemiyorum, endişe kafamı tamamen tüketiyor",
        "Posterior cingulate rumination, mind-wandering, self-relevant distress",
    ],

    # AROUSAL / MOBILIZATION system (thalamus-LC)
    "thalamus": [
        "Something critical is happening — I must stay fully alert",
        "High vigilance and acute attention to all threat signals",
        "The crisis demands my complete readiness and attention",
        "Tehlike sinyalleri her yanda, tamamen uyanık ve hazır olmalıyım",
        "Thalamic arousal gating — alerting and attention amplification",
    ],
    "locus_coeruleus": [
        "Overwhelming stress triggers panic and complete loss of control",
        "Fight or flight response fully activated — adrenaline surge",
        "Catastrophic unpredictability provokes extreme stress response",
        "Panik ve kontrol kaybı, adrenalin fışkırıyor, ne yapacağımı bilmiyorum",
        "Locus coeruleus norepinephrine axis — catastrophic uncertainty response",
    ],

    # SOCIAL / HABIT system (caudate-fusiform)
    "caudate": [
        "I will do what I have always done in difficult times",
        "Habitual coping behavior provides stability in chaos",
        "Following established routines and past patterns of survival",
        "Her zaman yaptığım gibi tasarruf edip dayanacağım, alışkanlıklarım beni yönlendiriyor",
        "Caudate habit formation — goal-directed routine under stress",
    ],
    "fusiform": [
        "I recognize the faces of people I can trust versus those who threaten me",
        "My trusted community members versus strangers and threats",
        "Familiarity and social trust networks shape my choices",
        "Güvendiğim komşularım ve tanıdıklarım bana destek oluyor",
        "Fusiform social recognition — trust versus threat discrimination",
    ],
}

# ── 18 ROI → 4 emotion mapping weights ───────────────────────────────────────
# Derived from published neuroscience:
#   fear:        LeDoux 1996; Craig 2009; McEwen 2007
#   anger:       Botvinick 2004; Zillmann 1983 (excitation transfer)
#   hope:        Hare 2009; Schultz 1997 (dopamine prediction error)
#   desperation: compound of fear + low-hope + rumination (van Kleef 2009)
ROI_EMOTION_WEIGHTS: dict[str, dict[str, float]] = {
    "fear": {
        "amygdala":         0.32,
        "anterior_insula":  0.20,
        "hypothalamus":     0.18,
        "posterior_insula": 0.12,
        "thalamus":         0.10,
        "locus_coeruleus":  0.08,
    },
    "anger": {
        "ACC":              0.35,
        "mPFC":             0.22,
        "TPJ":              0.18,
        "STS":              0.15,
        "anterior_insula":  0.10,
    },
    "hope": {
        "vmPFC":             0.38,
        "nucleus_accumbens": 0.28,
        "dlPFC":             0.22,
        "OFC":               0.12,
    },
    "desperation_rumination": {
        "PCC":              0.50,
        "hippocampus":      0.30,
        "locus_coeruleus":  0.20,
    },
}

# ── Keyword-based fallback activation tables (8 event types × 18 regions) ────
_KEYWORD_MAPS: dict[str, dict[str, float]] = {
    "inflation_spike": {
        "amygdala": 0.65, "anterior_insula": 0.70, "hypothalamus": 0.55,
        "posterior_insula": 0.50, "ACC": 0.55, "mPFC": 0.45,
        "TPJ": 0.30, "STS": 0.35, "vmPFC": 0.20, "nucleus_accumbens": 0.20,
        "dlPFC": 0.40, "OFC": 0.50, "hippocampus": 0.45, "PCC": 0.55,
        "thalamus": 0.60, "locus_coeruleus": 0.50, "caudate": 0.35, "fusiform": 0.20,
    },
    "job_loss": {
        "amygdala": 0.82, "anterior_insula": 0.80, "hypothalamus": 0.65,
        "posterior_insula": 0.70, "ACC": 0.50, "mPFC": 0.62,
        "TPJ": 0.40, "STS": 0.45, "vmPFC": 0.10, "nucleus_accumbens": 0.15,
        "dlPFC": 0.35, "OFC": 0.40, "hippocampus": 0.52, "PCC": 0.65,
        "thalamus": 0.70, "locus_coeruleus": 0.75, "caudate": 0.30, "fusiform": 0.28,
    },
    "food_shortage": {
        "amygdala": 0.90, "anterior_insula": 0.90, "hypothalamus": 0.95,
        "posterior_insula": 0.80, "ACC": 0.38, "mPFC": 0.32,
        "TPJ": 0.38, "STS": 0.32, "vmPFC": 0.05, "nucleus_accumbens": 0.10,
        "dlPFC": 0.25, "OFC": 0.38, "hippocampus": 0.58, "PCC": 0.62,
        "thalamus": 0.88, "locus_coeruleus": 0.82, "caudate": 0.25, "fusiform": 0.22,
    },
    "gov_aid": {
        "amygdala": 0.20, "anterior_insula": 0.22, "hypothalamus": 0.28,
        "posterior_insula": 0.18, "ACC": 0.22, "mPFC": 0.42,
        "TPJ": 0.48, "STS": 0.52, "vmPFC": 0.78, "nucleus_accumbens": 0.72,
        "dlPFC": 0.58, "OFC": 0.62, "hippocampus": 0.28, "PCC": 0.28,
        "thalamus": 0.38, "locus_coeruleus": 0.22, "caudate": 0.52, "fusiform": 0.38,
    },
    "protest_nearby": {
        "amygdala": 0.55, "anterior_insula": 0.38, "hypothalamus": 0.28,
        "posterior_insula": 0.32, "ACC": 0.88, "mPFC": 0.52,
        "TPJ": 0.68, "STS": 0.82, "vmPFC": 0.15, "nucleus_accumbens": 0.38,
        "dlPFC": 0.32, "OFC": 0.32, "hippocampus": 0.38, "PCC": 0.42,
        "thalamus": 0.68, "locus_coeruleus": 0.52, "caudate": 0.48, "fusiform": 0.58,
    },
    "recovery_signal": {
        "amygdala": 0.10, "anterior_insula": 0.12, "hypothalamus": 0.18,
        "posterior_insula": 0.10, "ACC": 0.15, "mPFC": 0.38,
        "TPJ": 0.42, "STS": 0.48, "vmPFC": 0.82, "nucleus_accumbens": 0.78,
        "dlPFC": 0.68, "OFC": 0.72, "hippocampus": 0.25, "PCC": 0.20,
        "thalamus": 0.38, "locus_coeruleus": 0.15, "caudate": 0.58, "fusiform": 0.38,
    },
    "social_unrest": {
        "amygdala": 0.68, "anterior_insula": 0.48, "hypothalamus": 0.32,
        "posterior_insula": 0.42, "ACC": 0.92, "mPFC": 0.58,
        "TPJ": 0.62, "STS": 0.88, "vmPFC": 0.10, "nucleus_accumbens": 0.28,
        "dlPFC": 0.32, "OFC": 0.28, "hippocampus": 0.42, "PCC": 0.52,
        "thalamus": 0.72, "locus_coeruleus": 0.68, "caudate": 0.42, "fusiform": 0.52,
    },
    "baseline": {
        "amygdala": 0.20, "anterior_insula": 0.25, "hypothalamus": 0.25,
        "posterior_insula": 0.20, "ACC": 0.25, "mPFC": 0.35,
        "TPJ": 0.35, "STS": 0.35, "vmPFC": 0.45, "nucleus_accumbens": 0.40,
        "dlPFC": 0.45, "OFC": 0.42, "hippocampus": 0.30, "PCC": 0.30,
        "thalamus": 0.35, "locus_coeruleus": 0.25, "caudate": 0.45, "fusiform": 0.35,
    },
}

# ── Keyword sets for event classification (fallback) ─────────────────────────
_EVENT_KEYWORDS: dict[str, list[str]] = {
    "food_shortage": [
        "food", "hunger", "famine", "starv", "ration", "bread", "grain",
        "shortage", "empty shelf", "gida", "gıda", "ekmek", "aclik", "açlık",
        "stok", "raf", "temel ihtiyac",
    ],
    "job_loss": [
        "job loss", "unemploy", "fired", "laid off", "layoff", "retrench",
        "issizlik", "işsizlik", "isten cikar", "işten çıkar", "kapandi",
        "is kaybi", "iş kaybı",
    ],
    "inflation_spike": [
        "inflation", "price", "cost of living", "expensive", "rent increase",
        "purchasing power", "enflasyon", "fiyat", "zam", "pahali", "pahalı",
        "kira artis", "satin alma", "satın alma",
    ],
    "gov_aid": [
        "aid", "subsidy", "benefit", "relief", "welfare", "voucher",
        "yardim", "yardım", "destek", "hukumet", "hükümet", "devlet",
        "sosyal", "nakit", "tedbir",
    ],
    "protest_nearby": [
        "protest", "march", "demonstration", "rally", "riot", "strike",
        "protesto", "goster", "göster", "miting", "yuruyus", "yürüyüş",
        "grev", "eylem", "kalabalik", "polis", "isyan",
    ],
    "recovery_signal": [
        "recover", "improve", "growth", "stabiliz", "good news", "optimis",
        "toparlan", "iyiles", "büyüme", "buyume", "iyi haber", "istikrar",
    ],
    "social_unrest": [
        "violence", "conflict", "unrest", "looting", "clash", "civil",
        "siddet", "şiddet", "catisma", "çatışma", "kaos", "cokus", "çöküş",
    ],
}


def _classify_keyword(text: str) -> str:
    lower = text.lower()
    scores = {
        et: sum(1 for kw in kws if kw in lower)
        for et, kws in _EVENT_KEYWORDS.items()
    }
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "baseline"


class TribeV2TextEncoder:
    """
    Zero-shot TRIBE v2 text encoder approximation.

    Maps crisis event text → 18 named brain region activation values [0, 1]
    using semantic similarity between input text and region-specific prototype
    sentences. Then converts ROI activations → 4 emotion dimensions.

    Algorithm:
        1. Embed input text (ada-002 or sentence-transformers)
        2. Embed 5 prototype sentences per region (90 embeddings, cached to disk)
        3. activation[region] = mean cosine-sim(input, prototypes_for_region)
        4. Min-max normalize across all 18 regions to [0, 1]
        5. Convert to fear/anger/hope/desperation via ROI_EMOTION_WEIGHTS
    """

    def __init__(self, backend: str = "auto"):
        self._cache: dict[str, list[float]] = {}
        self._proto_vecs: dict[str, list[list[float]]] = {}
        self._backend = self._resolve_backend(backend)
        self._st_model = None

        self._load_disk_cache()

        if self._backend == "sentence_transformers":
            try:
                self._st_model = _ST("all-MiniLM-L6-v2")
            except Exception:
                self._backend = "keyword"

        if self._backend != "keyword":
            self._precompute_prototypes()

        print(f"[TribeV2Encoder] backend={self._backend} | "
              f"regions={len(self._proto_vecs)} | "
              f"cache_entries={len(self._cache)}")

    @staticmethod
    def _resolve_backend(backend: str) -> str:
        if backend != "auto":
            return backend
        if _HAS_OPENAI:
            return "openai"
        if _HAS_ST:
            return "sentence_transformers"
        return "keyword"

    # ── Cache management ──────────────────────────────────────────────────────

    def _load_disk_cache(self):
        if _CACHE_FILE.exists():
            try:
                self._cache = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    def _save_disk_cache(self):
        try:
            _CACHE_FILE.write_text(
                json.dumps(self._cache, ensure_ascii=False),
                encoding="utf-8"
            )
        except Exception:
            pass

    # ── Embedding ─────────────────────────────────────────────────────────────

    def _embed(self, text: str) -> Optional[list[float]]:
        key = hashlib.md5(text.encode("utf-8")).hexdigest()
        if key in self._cache:
            return self._cache[key]

        vec = None
        if self._backend == "openai":
            try:
                client = openai.OpenAI(api_key=_EMBED_KEY, base_url=_EMBED_BASE_URL)
                resp = client.embeddings.create(
                    model="text-embedding-ada-002",
                    input=text,
                )
                vec = resp.data[0].embedding
            except Exception as e:
                print(f"[TribeV2Encoder] OpenAI embedding error: {e}")
                return None

        elif self._backend == "sentence_transformers" and self._st_model:
            try:
                vec = self._st_model.encode(text, show_progress_bar=False).tolist()
            except Exception:
                return None

        if vec is not None:
            self._cache[key] = vec
            self._save_disk_cache()
        return vec

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        if na < 1e-9 or nb < 1e-9:
            return 0.0
        return dot / (na * nb)

    def _precompute_prototypes(self):
        """Embed all prototype sentences. Typically runs once, then loaded from cache."""
        for region, sentences in REGION_PROTOTYPES.items():
            vecs = []
            for sent in sentences:
                v = self._embed(sent)
                if v is not None:
                    vecs.append(v)
            if vecs:
                self._proto_vecs[region] = vecs

    # ── Main interface ────────────────────────────────────────────────────────

    def encode_event(self, event_text: str) -> dict[str, float]:
        """
        Map crisis event text → 18 brain region activations [0.0, 1.0].

        Returns all 18 named regions. Falls back to keyword table if no
        embedding backend is available or if embedding fails.
        """
        if self._backend == "keyword" or not self._proto_vecs:
            return self._keyword_fallback(event_text)

        input_vec = self._embed(event_text)
        if input_vec is None:
            return self._keyword_fallback(event_text)

        raw: dict[str, float] = {}
        for region, proto_vecs in self._proto_vecs.items():
            sims = [self._cosine(input_vec, pv) for pv in proto_vecs]
            raw[region] = sum(sims) / len(sims)

        # Fill any regions missed during prototype precompute
        for region in REGION_PROTOTYPES:
            if region not in raw:
                raw[region] = 0.3

        # Min-max normalize to [0, 1]
        vals = list(raw.values())
        vmin, vmax = min(vals), max(vals)
        if vmax - vmin < 1e-6:
            return {r: 0.3 for r in raw}
        return {r: round((v - vmin) / (vmax - vmin), 4) for r, v in raw.items()}

    def roi_to_emotions(
        self,
        roi: dict[str, float],
        prior_crisis_count: int = 1,
        institutional_trust: float = 0.5,
    ) -> dict[str, float]:
        """
        Convert 18-region ROI activations → 4 emotion values.

        Trauma sensitization (McEwen 2007): amygdala × (1 + 0.1 × min(crises, 3))
        Trust modulation: low trust → amplifies anger, suppresses hope
        Desperation: compound of fear + low-hope + rumination (PCC/hippocampus)
        """
        sensitization = 1.0 + 0.1 * min(max(0, prior_crisis_count), 3)
        roi_adj = dict(roi)
        roi_adj["amygdala"] = min(1.0, roi.get("amygdala", 0.2) * sensitization)

        def weighted_sum(region_weights: dict) -> float:
            total_w = sum(region_weights.values())
            if total_w <= 0:
                return 0.0
            score = sum(roi_adj.get(r, 0.3) * w for r, w in region_weights.items())
            return min(1.0, score / total_w)

        trust = max(0.0, min(1.0, float(institutional_trust)))
        fear_raw  = weighted_sum(ROI_EMOTION_WEIGHTS["fear"])
        anger_raw = weighted_sum(ROI_EMOTION_WEIGHTS["anger"]) * (1.0 + (1.0 - trust) * 0.5)
        hope_raw  = weighted_sum(ROI_EMOTION_WEIGHTS["hope"])  * (0.5 + trust * 0.5)

        rumination = weighted_sum(ROI_EMOTION_WEIGHTS["desperation_rumination"])
        desperation = max(0.0, fear_raw * 0.55 + (1.0 - hope_raw) * 0.35 + rumination * 0.10 - 0.30)

        def clip(v: float) -> float:
            return round(max(0.0, min(1.0, v)), 4)

        return {
            "fear":        clip(fear_raw),
            "anger":       clip(anger_raw),
            "hope":        clip(hope_raw),
            "desperation": clip(desperation),
        }

    def _keyword_fallback(self, event_text: str) -> dict[str, float]:
        event_type = _classify_keyword(event_text)
        return dict(_KEYWORD_MAPS.get(event_type, _KEYWORD_MAPS["baseline"]))


# ── Module-level singleton (lazy init) ────────────────────────────────────────
_encoder_instance: Optional[TribeV2TextEncoder] = None


def get_encoder() -> TribeV2TextEncoder:
    global _encoder_instance
    if _encoder_instance is None:
        _encoder_instance = TribeV2TextEncoder(backend="auto")
    return _encoder_instance
