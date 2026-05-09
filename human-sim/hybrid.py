"""
hybrid.py — WVS-grounded decisions + LLM-generated Turkish reasoning

How it works:
  1. Run the full WVS simulation instantly (survey-grounded, no LLM, 0 cost)
  2. Load the resulting JSONL log
  3. For every non-trivial action (anything except NO_CHANGE), call LLM to generate
     a realistic Turkish-language reason sentence that matches the agent's demographic
     profile, household context, and the current crisis state
  4. Write an enriched JSONL log with the LLM reasons replacing debug text
  5. Export the enriched simulation-data.json

Cost estimate: ~50 tokens per reason × 7,000 interesting events ≈ 350K tokens
At deepseek-chat-v3 pricing ($0.27/1M in, $1.1/1M out): ~$0.40 total

Usage:
  python hybrid.py --scenario turkey_economic_crisis --showcase 50
  python hybrid.py --scenario turkey_economic_crisis --all   # reason for all agents
"""

import argparse
import json
import os
import sys
import glob
import random
import time
import hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

_HERE = os.path.dirname(os.path.abspath(__file__))

# ── LLM client setup ──────────────────────────────────────────────────────────
_env_path = os.path.join(_HERE, ".env")
if os.path.exists(_env_path):
    with open(_env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "deepseek/deepseek-chat-v3-0324"

HOUSING_TR   = {"own": "ev sahibi", "rent": "kiracı", "family": "aile evi"}
EDUCATION_TR = {"primary": "ilkokul", "secondary": "lise", "university": "üniversite", "postgrad": "yüksek lisans"}
EMPLOYMENT_TR = {
    "employed_formal":   "ücretli çalışan",
    "employed_informal": "kayıt dışı çalışan",
    "self_employed":     "serbest meslek",
    "unemployed":        "işsiz",
    "retired":           "emekli",
    "student":           "öğrenci",
    "homemaker":         "ev hanımı/reisi",
    "part_time":         "yarı zamanlı",
    "seasonal":          "mevsimlik işçi",
}
ACTION_TR = {
    "PROTECT_SAVINGS":   "birikimlerini koruma altına aldı",
    "CUT_FOOD":          "gıda harcamalarını kıstı",
    "CUT_TRANSPORT":     "ulaşım harcamalarını kıstı",
    "CUT_OTHER":         "diğer harcamalarını kıstı",
    "HELP_NEIGHBOR":     "komşusuna yardım etti",
    "SEEK_EXTRA_INCOME": "ek gelir arayışına girdi",
    "COMPLY":            "durumu kabul edip adapte olmaya çalıştı",
    "PROTEST":           "protestoya katıldı",
    "PLAN_MIGRATE":      "göç planı kurmaya başladı",
    "STOCKPILE":         "temel ihtiyaçları için stok yaptı",
    "ASK_HELP":          "çevresinden yardım istedi",
    "NO_CHANGE":         "bu hafta davranışını değiştirmedi",
}


def _call_llm(prompt: str, max_tokens: int = 80) -> str:
    """Single LLM call via OpenRouter. Returns response text or empty string."""
    if not OPENROUTER_API_KEY:
        return ""
    try:
        import urllib.request
        data = json.dumps({
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.7,
        }).encode("utf-8")
        req = urllib.request.Request(
            OPENROUTER_BASE_URL,
            data=data,
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "gecko-simulation",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"].strip()
    except Exception as e:
        return f"[LLM error: {e}]"


def _build_reason_prompt(record: dict) -> str:
    """Build a tight prompt for a 1-2 sentence Turkish reason."""
    action = record.get("action", "NO_CHANGE")
    obs = record.get("observation", {})
    profile = record.get("profile", {})
    tick = record.get("tick", 1)

    age = profile.get("age", 35)
    gender = "Kadın" if profile.get("gender") == "female" else "Erkek"
    edu = EDUCATION_TR.get(profile.get("education", "secondary"), "lise")
    emp = EMPLOYMENT_TR.get(profile.get("employment", "employed_formal"), "çalışan")
    housing = HOUSING_TR.get(profile.get("housing", "own"), "ev sahibi")
    hh_size = profile.get("household_size", 1)
    n_kids = profile.get("n_children", 0)
    income = profile.get("monthly_income_tl", 22000)
    food_floor = profile.get("food_floor_weekly_tl", 500)
    quintile = obs.get("income_quintile", 3)

    inflation = obs.get("inflation_multiplier", 1.0)
    savings_tl = obs.get("savings_tl", 0)
    savings_weeks = obs.get("savings_weeks_remaining", 5)
    stress = obs.get("stress_level", 0.3)
    fin_gap = obs.get("financial_gap_weekly_tl", 0)
    gov_aid = obs.get("gov_aid_active", False)

    action_desc = ACTION_TR.get(action, action)

    return f"""Sen Türkiye ekonomik krizi döneminde (2023) yaşayan bir kişisin. Hafta {tick}, enflasyon {inflation:.1f}x seviyesinde.

Profil: {age} yaşında {gender.lower()}, {edu} mezunu, {emp}, {housing}, {hh_size} kişilik hane{f', {n_kids} çocuk' if n_kids else ''}.
Aylık gelir: {income:,} TL | Birikim: {savings_tl:,.0f} TL ({savings_weeks:.1f} haftalık) | Stres: %{stress*100:.0f}
{'Haftalık gelir açığı: ' + f'{abs(fin_gap):,.0f} TL' if fin_gap < -100 else 'Gelir-gider dengeli'}
{'Devlet yardımı aktif.' if gov_aid else ''}
{'Haftalık minimum gıda harcaması: ' + f'{food_floor:,} TL (kesilemez)' if food_floor > 400 else ''}

Bu hafta şunu yaptın: {action_desc}

Bu kararı neden verdin? 1-2 cümleyle, birinci şahıs ağzından, gerçek ve içten bir şekilde anlat. Teknik terim kullanma. Sadece kararı açıkla."""


def generate_hybrid_reasons(
    log_path: str,
    out_path: str,
    showcase_ids: set = None,
    batch_size: int = 10,
    delay_between_batches: float = 0.5,
) -> str:
    """
    Read a WVS simulation log, generate LLM reasons for interesting actions,
    write enriched log. Returns path to enriched log.
    """
    print(f"Loading log: {log_path}")
    records = []
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    # Identify which records need LLM reasons
    to_enrich = []
    for i, rec in enumerate(records):
        if rec.get("event") != "agent_action":
            continue
        action = rec.get("action", "NO_CHANGE")
        if action == "NO_CHANGE":
            continue
        aid = rec.get("agent_id", "")
        if showcase_ids and aid not in showcase_ids:
            continue
        to_enrich.append(i)

    print(f"Records to enrich: {len(to_enrich)} / {len(records)}")
    if not OPENROUTER_API_KEY:
        print("[!] No OPENROUTER_API_KEY found. Writing log with survey reasons only.")
        with open(out_path, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return out_path

    # Process in batches
    enriched = 0
    for batch_start in range(0, len(to_enrich), batch_size):
        batch = to_enrich[batch_start:batch_start + batch_size]
        for idx in batch:
            rec = records[idx]
            prompt = _build_reason_prompt(rec)
            reason = _call_llm(prompt)
            if reason and not reason.startswith("[LLM"):
                records[idx]["reason"] = reason
                records[idx]["reason_source"] = "hybrid_llm"
                enriched += 1
            else:
                records[idx]["reason_source"] = "survey_fallback"

        progress = min(batch_start + batch_size, len(to_enrich))
        print(f"  Enriched {progress}/{len(to_enrich)} actions...", end="\r")
        if batch_start + batch_size < len(to_enrich):
            time.sleep(delay_between_batches)

    print(f"\nEnriched {enriched} / {len(to_enrich)} actions with LLM reasons.")

    with open(out_path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Enriched log saved: {out_path}")
    return out_path


def select_showcase_agents(log_path: str, n: int = 50) -> set:
    """
    Deterministically select n agents to enrich (10 per quintile),
    prioritising agents with interesting behavior (protest, migration, stress spikes).
    """
    records = []
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass

    agents: dict[str, dict] = {}
    for rec in records:
        if rec.get("event") != "agent_action":
            continue
        aid = rec.get("agent_id", "")
        if aid not in agents:
            agents[aid] = {
                "id": aid,
                "group": rec.get("group", ""),
                "quintile": rec.get("observation", {}).get("income_quintile", 3),
                "protest": False,
                "migrate": False,
                "high_stress": False,
            }
        action = rec.get("action", "")
        if action == "PROTEST":
            agents[aid]["protest"] = True
        if action == "PLAN_MIGRATE":
            agents[aid]["migrate"] = True
        stress = rec.get("observation", {}).get("stress_level", 0)
        if stress > 0.7:
            agents[aid]["high_stress"] = True

    # Score each agent by interestingness
    def score(a):
        return int(a["protest"]) * 3 + int(a["migrate"]) * 2 + int(a["high_stress"]) * 1

    # Select n agents, ensuring quintile balance where possible
    by_quintile: dict[int, list] = {q: [] for q in range(1, 6)}
    for a in agents.values():
        by_quintile[a["quintile"]].append(a)

    selected = set()
    per_q = max(1, n // 5)
    for q in range(1, 6):
        bucket = sorted(by_quintile[q], key=score, reverse=True)
        for a in bucket[:per_q]:
            selected.add(a["id"])

    # Fill remainder with highest-score agents across all quintiles
    remaining = sorted(agents.values(), key=score, reverse=True)
    for a in remaining:
        if len(selected) >= n:
            break
        selected.add(a["id"])

    return selected


def run_wvs_and_enrich(scenario: str, showcase_n: int, enrich_all: bool):
    """Full pipeline: run WVS sim → enrich with LLM → export."""
    import subprocess

    print("=== HYBRID MODE: WVS + LLM Reasoning ===\n")
    print("Step 1: Running WVS simulation (instant, no LLM)...")

    result = subprocess.run(
        [sys.executable, "run.py", "--wvs", "--scenario", scenario],
        cwd=_HERE, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    print(result.stdout[-500:] if len(result.stdout) > 500 else result.stdout)
    if result.returncode != 0:
        print("WVS run failed:", result.stderr[-200:])
        sys.exit(1)

    # Find latest WVS log
    logs = sorted(glob.glob(os.path.join(_HERE, "results", "run_wvs_base_*.jsonl")))
    if not logs:
        print("No WVS log found in results/")
        sys.exit(1)
    base_log = logs[-1]
    print(f"WVS log: {base_log}\n")

    # Select showcase agents
    if enrich_all:
        showcase_ids = None
        print("Step 2: Generating LLM reasons for ALL agents...")
    else:
        showcase_ids = select_showcase_agents(base_log, n=showcase_n)
        print(f"Step 2: Generating LLM reasons for {len(showcase_ids)} showcase agents...")

    enriched_log = base_log.replace(".jsonl", "_hybrid.jsonl")
    generate_hybrid_reasons(base_log, enriched_log, showcase_ids=showcase_ids)

    # Export
    print("\nStep 3: Exporting enriched simulation-data.json...")
    out_json = os.path.join(_HERE, "simulation-data.json")
    from export_demo_data import export
    export(enriched_log, out_json)
    print(f"\nDone! Enriched data: {out_json}")
    print("Run `python ../build_demo.py` to rebuild the HTML demo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hybrid WVS+LLM simulation runner")
    parser.add_argument("--scenario", default="turkey_economic_crisis",
                        help="Scenario name (default: turkey_economic_crisis)")
    parser.add_argument("--showcase", type=int, default=50,
                        help="Number of agents to enrich with LLM reasons (default: 50)")
    parser.add_argument("--all", action="store_true",
                        help="Enrich ALL agents (expensive, ~$1-2)")
    args = parser.parse_args()

    run_wvs_and_enrich(args.scenario, args.showcase, args.all)
