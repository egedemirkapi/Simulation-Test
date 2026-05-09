"""
tribe_emotions.py — TRIBE v2 neural emotional grounding for behavioral simulation.

This module is the integration layer between tribe_v2_encoder.py (which produces
18 brain-region ROI activations from text) and the behavioral model (which needs
4-dimensional emotion state: fear, anger, hope, desperation).

Public API (unchanged from previous version):
    get_event_emotion_delta(event_text, current_emotions, prior_crisis_count, trust)
        → {"fear": delta, "anger": delta, "hope": delta, "desperation": delta}

    tribe_emotion_summary(event_text)
        → "amygdala=0.72 [inflation_spike] -> fear+0.18, anger+0.06, hope-0.12"

Upgrade from previous version:
    BEFORE: 8 hardcoded event types × 4 ROIs → emotions (static lookup table)
    NOW:    LLM embedding → 18 named brain regions → 4 emotions (semantic pipeline)

    The 18-region approach is grounded in:
    - Vos et al. (arXiv:2508.09337): text-embedding-ada-002 → 18 emotion brain regions
    - TRIBE v2 (Meta FAIR 2026): text → LLaMA 3.2-3B → cortical BOLD predictions
    - LeDoux 1996, Craig 2009, Botvinick 2004, Hare 2009 (ROI → emotion mapping)

Backward compatibility:
    The old CRISIS_ROI_MAPPINGS and classify_event() are preserved as fallback
    utilities and for callers that still reference them directly.
"""

from __future__ import annotations

from typing import Optional

# ── Import encoder (with graceful fallback) ───────────────────────────────────
_encoder = None
_HAS_ENCODER = False

try:
    from tribe_v2_encoder import get_encoder, _classify_keyword
    _HAS_ENCODER = True
except ImportError:
    pass


def _get_encoder():
    global _encoder
    if _encoder is None and _HAS_ENCODER:
        try:
            _encoder = get_encoder()
        except Exception as e:
            print(f"[TribeEmotions] Encoder init failed: {e}")
    return _encoder


# ── Legacy 4-ROI mapping (kept for backward compatibility) ────────────────────
CRISIS_ROI_MAPPINGS: dict[str, dict[str, float]] = {
    "inflation_spike":  {"amygdala": 0.6,  "insula": 0.7,  "vmPFC": 0.2,  "ACC": 0.5},
    "job_loss":         {"amygdala": 0.8,  "insula": 0.8,  "vmPFC": 0.1,  "ACC": 0.4},
    "gov_aid":          {"amygdala": 0.2,  "insula": 0.3,  "vmPFC": 0.7,  "ACC": 0.2},
    "protest_nearby":   {"amygdala": 0.5,  "insula": 0.3,  "vmPFC": 0.2,  "ACC": 0.8},
    "food_shortage":    {"amygdala": 0.9,  "insula": 0.9,  "vmPFC": 0.05, "ACC": 0.3},
    "recovery_signal":  {"amygdala": 0.1,  "insula": 0.2,  "vmPFC": 0.8,  "ACC": 0.1},
    "social_unrest":    {"amygdala": 0.6,  "insula": 0.4,  "vmPFC": 0.15, "ACC": 0.9},
    "baseline":         {"amygdala": 0.15, "insula": 0.2,  "vmPFC": 0.45, "ACC": 0.2},
}


def classify_event(event_text: str) -> str:
    """Classify event text → canonical event type name. Legacy keyword approach."""
    if _HAS_ENCODER:
        try:
            return _classify_keyword(event_text)
        except Exception:
            pass
    # inline fallback
    lower = event_text.lower()
    keyword_map = {
        "food_shortage":  ["food", "hunger", "gida", "gıda", "ekmek", "aclik"],
        "job_loss":       ["unemploy", "fired", "issizlik", "işsizlik", "isten cikar"],
        "inflation_spike":["inflation", "price", "enflasyon", "fiyat", "zam"],
        "gov_aid":        ["aid", "subsidy", "relief", "yardim", "yardım"],
        "protest_nearby": ["protest", "march", "protesto", "grev"],
        "recovery_signal":["recover", "improve", "toparlan"],
        "social_unrest":  ["violence", "unrest", "kaos", "siddet", "şiddet"],
    }
    scores = {et: sum(1 for kw in kws if kw in lower) for et, kws in keyword_map.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "baseline"


# ── Core functions ────────────────────────────────────────────────────────────

def get_event_emotion_delta(
    event_text: str,
    current_emotions: dict[str, float],
    prior_crisis_count: int = 1,
    institutional_trust: float = 0.5,
) -> dict[str, float]:
    """
    Compute per-tick emotion deltas triggered by a crisis event.

    Uses 40% per-tick blending speed so emotions shift toward the neural
    target state gradually (temporal dynamics of affective response).

    Pipeline:
        event_text
            → TribeV2TextEncoder.encode_event()  (18 ROI activations)
            → TribeV2TextEncoder.roi_to_emotions()  (4 emotions)
            → delta = (target - current) * 0.4

    Falls back to legacy 4-ROI keyword approach if encoder unavailable.
    """
    enc = _get_encoder()

    if enc is not None:
        try:
            roi_18 = enc.encode_event(event_text)
            target = enc.roi_to_emotions(
                roi_18,
                prior_crisis_count=prior_crisis_count,
                institutional_trust=institutional_trust,
            )
        except Exception:
            target = _legacy_target(event_text, prior_crisis_count, institutional_trust)
    else:
        target = _legacy_target(event_text, prior_crisis_count, institutional_trust)

    UPDATE_SPEED = 0.4
    return {
        emotion: round((target[emotion] - float(current_emotions.get(emotion, 0.0))) * UPDATE_SPEED, 4)
        for emotion in ("fear", "anger", "hope", "desperation")
    }


def tribe_emotion_summary(event_text: str) -> str:
    """
    One-line summary of dominant ROI activations and resulting emotion deltas.

    Example:
        "amygdala=0.80 [inflation_spike] -> fear+0.18, anger+0.06, hope-0.12, desperation+0.09"
    """
    enc = _get_encoder()

    event_type = classify_event(event_text)

    if enc is not None:
        try:
            roi_18 = enc.encode_event(event_text)
            amygdala_val = roi_18.get("amygdala", 0.0)
            baseline_roi = enc.encode_event("No major event this week.")
            baseline_emotions = enc.roi_to_emotions(baseline_roi)
            deltas = get_event_emotion_delta(event_text, baseline_emotions)
        except Exception:
            roi_18 = {}
            amygdala_val = CRISIS_ROI_MAPPINGS.get(event_type, {}).get("amygdala", 0.2)
            deltas = _legacy_deltas(event_text)
    else:
        amygdala_val = CRISIS_ROI_MAPPINGS.get(event_type, {}).get("amygdala", 0.2)
        deltas = _legacy_deltas(event_text)

    parts = []
    for emotion, delta in deltas.items():
        sign = "+" if delta >= 0 else ""
        parts.append(f"{emotion}{sign}{delta:.2f}")

    return f"amygdala={amygdala_val:.2f} [{event_type}] -> {', '.join(parts)}"


# ── Legacy path (4-ROI keyword) ───────────────────────────────────────────────

def _legacy_target(
    event_text: str,
    prior_crisis_count: int,
    institutional_trust: float,
) -> dict[str, float]:
    event_type = classify_event(event_text)
    roi = CRISIS_ROI_MAPPINGS.get(event_type, CRISIS_ROI_MAPPINGS["baseline"])
    return _legacy_roi_to_emotions(roi, prior_crisis_count, institutional_trust)


def _legacy_roi_to_emotions(
    roi: dict[str, float],
    prior_crisis_count: int = 1,
    institutional_trust: float = 0.5,
) -> dict[str, float]:
    amygdala = float(roi.get("amygdala", 0.15))
    insula   = float(roi.get("insula",   0.20))
    vmPFC    = float(roi.get("vmPFC",    0.45))
    ACC      = float(roi.get("ACC",      0.20))
    trust    = max(0.0, min(1.0, float(institutional_trust)))

    sensitization = 1.0 + 0.1 * min(max(0, prior_crisis_count), 3)
    amygdala_eff = min(1.0, amygdala * sensitization)

    fear        = min(1.0, amygdala_eff * 0.7 + insula * 0.3)
    anger       = min(1.0, (ACC * 0.6 + insula * 0.3 + amygdala_eff * 0.1) * (1.0 - trust))
    hope        = min(1.0, (vmPFC * 0.8 + (1.0 - amygdala_eff) * 0.2) * trust)
    desperation = max(0.0, fear * 0.58 + (1.0 - hope) * 0.42 - 0.3)

    def clip(v: float) -> float:
        return round(max(0.0, min(1.0, v)), 4)
    return {"fear": clip(fear), "anger": clip(anger), "hope": clip(hope), "desperation": clip(desperation)}


def _legacy_deltas(event_text: str) -> dict[str, float]:
    baseline = _legacy_roi_to_emotions(CRISIS_ROI_MAPPINGS["baseline"])
    target   = _legacy_target(event_text, 1, 0.5)
    return {e: round((target[e] - baseline[e]) * 0.4, 4) for e in ("fear", "anger", "hope", "desperation")}
