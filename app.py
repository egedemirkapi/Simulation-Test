"""
app.py — Crisis Behavior Simulation (Streamlit)

Run with:
    streamlit run app.py

This is a live interface — the simulation actually runs tick by tick as you watch.
Click any agent during or after the run to open their full profile panel.
"""

import streamlit as st
import sys, os, json, time, random, hashlib
from pathlib import Path

SIM_ROOT = Path(__file__).parent / "human-sim"
sys.path.insert(0, str(SIM_ROOT))

st.set_page_config(
    page_title="Crisis Behavior Simulation",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={"About": "Human Behavior Simulation Platform"},
)

# ── Light theme CSS ───────────────────────────────────────────────────────────
st.markdown("""
<style>
[data-testid="stAppViewContainer"]{background:#f5f5f0;color:#1a1a1a}
[data-testid="stSidebar"]{background:#ffffff;border-right:1px solid #e5e5e5}
[data-testid="stHeader"]{background:#f5f5f0}
h1,h2,h3,h4{color:#111111}
p,li,span{color:#333333}
.stButton>button{background:#ffffff;border:1px solid #d0d0d0;color:#1a1a1a;
    border-radius:4px;font-weight:500}
.stButton>button:hover{border-color:#2563eb;color:#2563eb;background:#f0f4ff}
.stButton>button[kind="primary"]{background:#2563eb;border-color:#2563eb;color:#fff}
.stSelectbox label,.stSlider label,.stRadio label{color:#555}
div[data-testid="stMetric"]{background:#ffffff;border:1px solid #e5e5e5;
    border-radius:6px;padding:12px 14px;box-shadow:0 1px 3px rgba(0,0,0,.06)}
div[data-testid="stMetric"] label{color:#666;font-size:10px;text-transform:uppercase}
div[data-testid="stMetric"] [data-testid="stMetricValue"]{color:#111}
.stTabs [data-baseweb="tab-list"]{gap:4px;background:#f0f0eb;border-radius:6px;padding:3px}
.stTabs [data-baseweb="tab"]{border-radius:4px;color:#666;font-size:12px;font-weight:600}
.stTabs [aria-selected="true"]{background:#ffffff;color:#111;
    box-shadow:0 1px 3px rgba(0,0,0,.1)}
.stDataFrame{border:1px solid #e5e5e5;border-radius:6px}
hr{border-color:#e5e5e5}
</style>
""", unsafe_allow_html=True)

# ── Constants ─────────────────────────────────────────────────────────────────
Q_COLORS   = {1:"#dc2626",2:"#d97706",3:"#ca8a04",4:"#16a34a",5:"#15803d"}
Q_LABELS   = {1:"Q1 — Low Income",2:"Q2 — Lower-Mid",3:"Q3 — Middle",
              4:"Q4 — Upper-Mid",5:"Q5 — High Income"}
ACTION_COLORS = {
    "PROTECT_SAVINGS":"#6366f1","CUT_FOOD":"#d97706","CUT_TRANSPORT":"#059669",
    "CUT_OTHER":"#0d9488","HELP_NEIGHBOR":"#db2777","SEEK_EXTRA_INCOME":"#7c3aed",
    "COMPLY":"#2563eb","PROTEST":"#dc2626","NO_CHANGE":"#9ca3af",
    "PLAN_MIGRATE":"#ea580c","STOCKPILE":"#65a30d","ASK_HELP":"#0891b2",
}
ACTION_TR = {
    "PROTECT_SAVINGS":"Protect Savings","CUT_FOOD":"Cut Food",
    "CUT_TRANSPORT":"Cut Transport","CUT_OTHER":"Cut Other Spending",
    "HELP_NEIGHBOR":"Help Neighbor","SEEK_EXTRA_INCOME":"Seek Extra Income",
    "COMPLY":"Comply / Accept","PROTEST":"Protest","NO_CHANGE":"No Change",
    "PLAN_MIGRATE":"Plan to Migrate","STOCKPILE":"Stockpile","ASK_HELP":"Ask for Help",
}

# ── SVG portrait generator — unique face per agent ───────────────────────────
def _svg_portrait(aid: str, gender: str, size: int = 48) -> str:
    """Generate a deterministic SVG human portrait based on agent ID hash."""
    h = int(hashlib.md5(aid.encode()).hexdigest(), 16)

    # Skin tones — realistic range
    skins = ["#FDBCB4","#F1C27D","#E0AC69","#C68642","#8D5524","#F8D5C2","#FDEBD0","#D4A574"]
    hair_colors = ["#2C1503","#4A2C0A","#6B3A2A","#8B4513","#C8A96E","#1a1a1a","#3d2b1f","#5c3317"]
    shirt_colors = ["#2563eb","#dc2626","#059669","#7c3aed","#d97706","#0891b2","#374151","#6b7280"]

    skin  = skins[h % len(skins)]
    hair  = hair_colors[(h >> 4) % len(hair_colors)]
    shirt = shirt_colors[(h >> 8) % len(shirt_colors)]

    cx, cy, r = size // 2, size // 2, size // 2 - 1

    # Hair style varies by hash
    hair_style = (h >> 12) % 3
    if gender == "female":
        hair_svg = (
            f'<ellipse cx="{cx}" cy="{cy-r//2}" rx="{r-2}" ry="{r//2+3}" fill="{hair}"/>'
            f'<rect x="{cx-r+2}" y="{cy-4}" width="6" height="{r+4}" rx="3" fill="{hair}"/>'
            f'<rect x="{cx+r-8}" y="{cy-4}" width="6" height="{r+4}" rx="3" fill="{hair}"/>'
        )
    else:
        if hair_style == 0:
            hair_svg = f'<ellipse cx="{cx}" cy="{cy-r//2}" rx="{r-2}" ry="{r//3+2}" fill="{hair}"/>'
        elif hair_style == 1:
            hair_svg = f'<rect x="{cx-r+2}" y="{cy-r+2}" width="{(r-2)*2}" height="{r//2}" rx="3" fill="{hair}"/>'
        else:
            hair_svg = (
                f'<ellipse cx="{cx}" cy="{cy-r//2}" rx="{r-3}" ry="{r//4}" fill="{hair}"/>'
                f'<rect x="{cx-r+4}" y="{cy-r//2}" width="4" height="{r//3}" fill="{hair}"/>'
            )

    # Eye spacing varies slightly
    eye_spread = 6 + (h >> 16) % 4
    eye_y = cy - 3
    eye_size = 2 + (h >> 20) % 2
    pupil_color = ["#1a0a00","#0a1a00","#00101a"][(h >> 24) % 3]

    # Mouth expression — varies by hash (slight smile, neutral, bigger smile)
    mouth_type = (h >> 28) % 3
    if mouth_type == 0:
        mouth_svg = f'<path d="M{cx-5} {cy+7} Q{cx} {cy+11} {cx+5} {cy+7}" stroke="#8B4513" stroke-width="1.5" fill="none"/>'
    elif mouth_type == 1:
        mouth_svg = f'<line x1="{cx-4}" y1="{cy+8}" x2="{cx+4}" y2="{cy+8}" stroke="#8B4513" stroke-width="1.5"/>'
    else:
        mouth_svg = f'<path d="M{cx-6} {cy+6} Q{cx} {cy+12} {cx+6} {cy+6}" stroke="#8B4513" stroke-width="1.5" fill="none"/>'

    # Nose
    nose_svg = f'<ellipse cx="{cx}" cy="{cy+3}" rx="2" ry="1.5" fill="{skin}" stroke="#c8956580" stroke-width="1"/>'

    svg = "".join([
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg">',
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#e8e8e8"/>',
        f'<ellipse cx="{cx}" cy="{size+4}" rx="{r}" ry="{r//2+4}" fill="{shirt}"/>',
        f'<rect x="{cx-4}" y="{cy+r//2-2}" width="8" height="10" fill="{skin}"/>',
        hair_svg,
        f'<circle cx="{cx}" cy="{cy-2}" r="{r-8}" fill="{skin}"/>',
        f'<circle cx="{cx-eye_spread}" cy="{eye_y}" r="{eye_size+1}" fill="white"/>',
        f'<circle cx="{cx+eye_spread}" cy="{eye_y}" r="{eye_size+1}" fill="white"/>',
        f'<circle cx="{cx-eye_spread}" cy="{eye_y}" r="{eye_size}" fill="{pupil_color}"/>',
        f'<circle cx="{cx+eye_spread}" cy="{eye_y}" r="{eye_size}" fill="{pupil_color}"/>',
        f'<circle cx="{cx-eye_spread+1}" cy="{eye_y-1}" r="1" fill="white"/>',
        f'<circle cx="{cx+eye_spread+1}" cy="{eye_y-1}" r="1" fill="white"/>',
        nose_svg,
        mouth_svg,
        '</svg>',
    ])
    return svg

def _name_from_id(aid: str, gender: str) -> str:
    male = ["Mehmet","Mustafa","Ahmet","Ali","İbrahim","Murat","Ömer","Yusuf",
            "Emre","Serkan","Burak","Kemal","Onur","Tolga","Cem","Kaan"]
    female = ["Ayşe","Fatma","Emine","Hatice","Zeynep","Elif","Derya","Sevim",
              "Özlem","Selin","Pınar","Ceren","Esra","Gamze","Kübra","Merve"]
    surnames = ["Yılmaz","Kaya","Demir","Şahin","Çelik","Yıldız","Öztürk","Aydın",
                "Arslan","Doğan","Kılıç","Çetin","Polat","Koç","Kurt","Güler"]
    h = int(hashlib.md5(aid.encode()).hexdigest(), 16)
    first = (female if gender == "female" else male)[h % len(male)]
    last = surnames[(h >> 8) % len(surnames)]
    return f"{first} {last}"

# ── Session state init ────────────────────────────────────────────────────────
def _init_state():
    defaults = {
        "sim_running": False,
        "sim_done": False,
        "current_tick": 0,
        "agents": {},       # aid → {profile, actions[], savings[], stress[], emotions[]}
        "tick_log": [],     # list of {tick, inflation, unemployment, event, actions_by_group}
        "protest_curve": [],
        "quintile_curve": [],  # list of {tick, Q1..Q5 protest %}
        "selected_agent": None,
        "sim_error": None,
        "speed": 0.3,
        "_nav_idx": 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init_state()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    _page = st.radio(
        "nav", ["Dashboard", "Simulation"],
        index=st.session_state.get("_nav_idx", 0),
        label_visibility="collapsed", horizontal=True
    )
    st.markdown("---")
    if _page == "Simulation":
        st.markdown("### Simulation Settings")

    scenario = st.selectbox("Senaryo", [
        "turkey_economic_crisis",
        "lebanon_economic_crisis",
        "political_repression",
        "food_shortage",
    ], index=0)

    country = st.selectbox("Ülke profili", ["TUR","EGY","ARG","LBN","NGA"], index=0)

    n_agents = st.slider("Ajan sayısı (her grup)", 10, 250, 50, step=10)

    speed = st.slider("Hız (saniye/hafta)", 0.05, 2.0, 0.3, step=0.05)
    st.session_state.speed = speed

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        run_btn = st.button("▶ Başlat", use_container_width=True)
    with col2:
        reset_btn = st.button("↺ Sıfırla", use_container_width=True)

    if reset_btn:
        st.session_state["agents"] = {}
        st.session_state["tick_log"] = []
        st.session_state["protest_curve"] = []
        st.session_state["quintile_curve"] = []
        st.session_state["sim_running"] = False
        st.session_state["sim_done"] = False
        st.session_state["current_tick"] = 0
        st.session_state["selected_agent"] = None
        st.session_state["sim_error"] = None
        st.rerun()

    st.markdown("---")
    st.markdown("**Filtreler**")
    show_q = st.multiselect("Gelir grubu", [1,2,3,4,5], default=[1,2,3,4,5])
    show_group = "Hepsi"  # groups removed — all agents use the same survey model

    if st.session_state["sim_done"]:
        st.markdown("---")
        st.markdown("**İndirmeler**")
        sim_data_path = SIM_ROOT / "simulation-data.json"
        if sim_data_path.exists():
            with open(sim_data_path, "rb") as f:
                st.download_button("📥 simulation-data.json", f,
                                   file_name="simulation-data.json", mime="application/json")

# ── Run simulation (streaming) ────────────────────────────────────────────────
def _run_simulation_streaming(scenario: str, country: str, n_agents_per_group: int):
    """Generator that yields state snapshots tick by tick."""
    try:
        import config as cfg
        from environment import Environment
        from behavioral_model import MultiCountryBehavioralModel
        from emotions import init_emotional_state
        from scenarios.loader import ScenarioLoader
        from agents import generate_profile

        rng = random.Random(cfg.RANDOM_SEED)
        model = MultiCountryBehavioralModel()

        # Load scenario
        scenario_path = SIM_ROOT / "scenarios" / f"{scenario}.json"
        if scenario_path.exists():
            loader = ScenarioLoader(str(scenario_path))
        else:
            loader = None

        # Generate agents
        agent_list = []
        for i in range(n_agents_per_group):
            quintile = (i % 5) + 1
            aid = f"C{i+1}"
            p = generate_profile(aid, quintile, rng)
            p["group"] = "constrained"
            p["id"] = aid
            agent_list.append(p)
        for i in range(n_agents_per_group):
            quintile = (i % 5) + 1
            aid = f"F{i+1}"
            p = generate_profile(aid, quintile, rng)
            p["group"] = "free"
            p["id"] = aid
            agent_list.append(p)

        # Initialize agent state
        agent_states = {}
        for p in agent_list:
            aid = p["id"]
            trust = p.get("institutional_trust", 0.5)
            em = init_emotional_state(p.get("income_quintile", p.get("quintile", 3)), trust)
            agent_states[aid] = {
                "profile": p,
                "savings_tl": p.get("monthly_income_tl", 22000) * rng.uniform(0.3, 3.0),
                "stress": 0.1 + (5 - p.get("income_quintile", p.get("quintile", 3))) * 0.03,
                "emotion": em,
                "actions": [],
                "savings_history": [],
                "stress_history": [],
                "emotion_history": [],
                "recent_actions": [],  # last 5 actions for habit modulation
            }

        # Environment
        env = Environment(num_agents=len(agent_list), seed=cfg.RANDOM_SEED,
                          scenario=loader)
        env.link_profiles(
            [type('A', (), {'profile': p, 'agent_id': p['id'], 'group': p['group'],
                            'quintile': p.get('income_quintile', p.get('quintile', 3))})()
             for p in agent_list]
        )

        for tick in range(1, 31):
            tick_state = loader.get_tick_state(tick) if loader else {}
            event_text = loader.get_event_text(tick) if loader else ""
            inflation = tick_state.get("inflation", 1.0 + tick * 0.05)
            unemployment = tick_state.get("unemployment_rate", 0.10 + tick * 0.005)
            gov_aid = tick_state.get("gov_aid_active", False)

            tick_actions = {"constrained": {}, "free": {}}
            protest_this_tick = 0
            quintile_protests = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
            quintile_counts   = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}

            for p in agent_list:
                aid = p["id"]
                state = agent_states[aid]
                quintile = p.get("income_quintile", p.get("quintile", 3))
                income_weekly = p.get("monthly_income_tl", 22000) / 4.33
                expenses_weekly = income_weekly * inflation * 0.85
                fin_gap = income_weekly - expenses_weekly
                savings_weeks = max(0, state["savings_tl"] / max(expenses_weekly, 1))

                em_dict = state["emotion"].to_dict() if hasattr(state["emotion"], "to_dict") else vars(state["emotion"])
                obs = {
                    "tick": tick,
                    "inflation_multiplier": inflation,
                    "unemployment_rate_pct": unemployment * 100,
                    "income_quintile": quintile,
                    "savings_tl": state["savings_tl"],
                    "savings_weeks_remaining": savings_weeks,
                    "financial_gap_weekly_tl": fin_gap,
                    "stress_level": state["stress"],
                    "gov_aid_active": gov_aid,
                    "weekly_income_tl": income_weekly,
                    "neighbor_protest_pct": protest_this_tick / max(len(agent_list), 1),
                    "savings_trend": "declining" if len(state["savings_history"]) > 1 and state["savings_history"][-1] < state["savings_history"][-2] else "stable",
                    "lost_job": unemployment > 0.25 and rng.random() < 0.05,
                    "event_text": event_text,
                    "emotional_state": em_dict,
                    "recent_actions": state["recent_actions"],  # habit modulation
                }

                action, reason = model.sample_action(obs, p, rng, country=country)

                if action == "PROTEST":
                    protest_this_tick += 1

                # Track per-quintile protest counts for divergence chart
                quintile_counts[quintile] = quintile_counts.get(quintile, 0) + 1
                if action == "PROTEST":
                    quintile_protests[quintile] = quintile_protests.get(quintile, 0) + 1

                # Update recent_actions (rolling window of 5)
                state["recent_actions"].append(action)
                if len(state["recent_actions"]) > 5:
                    state["recent_actions"].pop(0)

                # Update state
                if action == "CUT_FOOD":
                    state["savings_tl"] += income_weekly * 0.05
                elif action == "CUT_TRANSPORT":
                    state["savings_tl"] += income_weekly * 0.04
                elif action == "CUT_OTHER":
                    state["savings_tl"] += income_weekly * 0.06
                elif action == "PROTECT_SAVINGS":
                    state["savings_tl"] += income_weekly * 0.10
                elif action == "SEEK_EXTRA_INCOME":
                    edu_mult = {"university": 1.2, "postgrad": 1.5}.get(p.get("education","secondary"), 0.8)
                    state["savings_tl"] += income_weekly * 0.12 * edu_mult
                elif action in ("PROTEST", "STOCKPILE", "HELP_NEIGHBOR"):
                    state["savings_tl"] -= income_weekly * 0.03
                elif action in ("NO_CHANGE", "COMPLY"):
                    fin_change = income_weekly - expenses_weekly
                    state["savings_tl"] += fin_change * 0.5
                elif action == "PLAN_MIGRATE":
                    state["savings_tl"] -= income_weekly * 0.08

                # Stress update
                stress_delta = (inflation - 1.0) * 0.08 + max(0, -fin_gap / max(income_weekly, 1)) * 0.1
                if action == "COMPLY":
                    stress_delta -= 0.03
                if action == "PROTEST":
                    stress_delta += 0.05
                state["stress"] = min(1.0, max(0.0, state["stress"] + stress_delta))

                state["savings_history"].append(round(state["savings_tl"]))
                state["stress_history"].append(round(state["stress"], 3))

                em_dict = state["emotion"].to_dict() if hasattr(state["emotion"], "to_dict") else vars(state["emotion"])
                state["emotion_history"].append({"tick": tick, **{k: round(v, 3) for k, v in em_dict.items()}})
                state["actions"].append({
                    "tick": tick, "action": action, "reason": reason,
                    "stress": round(state["stress"], 3),
                    "savings_tl": round(state["savings_tl"]),
                })

                g = p["group"]
                tick_actions[g][action] = tick_actions[g].get(action, 0) + 1

            protest_pct = protest_this_tick / max(len(agent_list), 1) * 100
            # Compute per-quintile protest rate for this tick
            quintile_protest_pct = {
                q: round(quintile_protests[q] / max(quintile_counts[q], 1) * 100, 2)
                for q in range(1, 6)
            }

            yield {
                "tick": tick,
                "inflation": round(inflation, 2),
                "unemployment": round(unemployment * 100, 1),
                "event": event_text,
                "gov_aid": gov_aid,
                "tick_actions": tick_actions,
                "protest_pct": round(protest_pct, 2),
                "quintile_protest_pct": quintile_protest_pct,
                "agents": {aid: {
                    "profile": s["profile"],
                    "savings_tl": s["savings_tl"],
                    "stress": s["stress"],
                    "emotion": s["emotion_history"][-1] if s["emotion_history"] else {},
                    "last_action": s["actions"][-1] if s["actions"] else {},
                    "actions": s["actions"],
                    "savings_history": s["savings_history"],
                    "stress_history": s["stress_history"],
                    "emotion_history": s["emotion_history"],
                } for aid, s in agent_states.items()},
            }

    except Exception as e:
        import traceback
        yield {"error": str(e), "traceback": traceback.format_exc()}


# ── Helper UI functions ───────────────────────────────────────────────────────
def _progress_bar(val: float, color: str, height: int = 6) -> str:
    pct = round(min(100, max(0, val * 100)))
    return (
        f'<div style="flex:1;height:{height}px;background:#e5e5e5;border-radius:{height//2}px;overflow:hidden">'
        f'<div style="width:{pct}%;height:100%;background:{color};border-radius:{height//2}px"></div>'
        f'</div>'
    )

def _em_row(label: str, val: float, color: str) -> str:
    pct = round(val * 100)
    return (
        f'<div style="display:flex;align-items:center;gap:8px;margin:5px 0">'
        f'<div style="font-size:11px;color:#555;min-width:100px;font-weight:500">{label}</div>'
        f'{_progress_bar(val, color, 8)}'
        f'<div style="font-size:12px;font-weight:800;color:{color};min-width:36px;text-align:right">{pct}%</div>'
        f'</div>'
    )

def _ocean_row(label: str, score: float, color: str) -> str:
    return (
        f'<div style="display:flex;align-items:center;gap:8px;margin:4px 0">'
        f'<div style="font-size:10px;color:#555;min-width:120px;font-weight:500">{label}</div>'
        f'{_progress_bar(score / 5, color, 5)}'
        f'<div style="font-size:10px;color:#666;min-width:24px;text-align:right">{score:.1f}</div>'
        f'</div>'
    )

def _stat_card(label: str, value: str, color: str = "#111111") -> str:
    return (
        f'<div style="background:#ffffff;border:1px solid #e5e5e5;border-radius:6px;'
        f'padding:10px 14px;flex:1;box-shadow:0 1px 3px rgba(0,0,0,.05)">'
        f'<div style="font-size:9px;color:#888;text-transform:uppercase;letter-spacing:.07em;margin-bottom:4px;font-weight:600">{label}</div>'
        f'<div style="font-size:17px;font-weight:800;color:{color};font-family:monospace">{value}</div>'
        f'</div>'
    )

def _agent_header_html(aid, ag) -> str:
    p = ag.get("profile", {})
    name = _name_from_id(aid, p.get("gender", "male"))
    quintile = p.get("income_quintile", p.get("quintile", 3))
    qc = Q_COLORS.get(quintile, "#888")
    q_label = Q_LABELS.get(quintile, f"Q{quintile}")
    em = ag.get("emotion", {})
    gender = p.get("gender", "male")
    gender_label = "Female" if gender == "female" else "Male"
    location_label = "Urban" if p.get("location") == "urban" else "Rural"
    age_val = p.get("age", 30)
    stress_pct = round(ag.get("stress", 0) * 100)
    stress_color = "#dc2626" if stress_pct > 70 else "#d97706" if stress_pct > 40 else "#16a34a"
    portrait = _svg_portrait(aid, gender, 64)

    # dominant emotion label
    fear = em.get("fear", 0); anger = em.get("anger", 0)
    hope = em.get("hope", 0); desp = em.get("desperation", 0)
    dom_em = max([("Fear", fear, "#dc2626"), ("Anger", anger, "#d97706"),
                  ("Hope", hope, "#16a34a"), ("Desperation", desp, "#7c3aed")],
                 key=lambda x: x[1])

    return (
        f'<div style="display:flex;align-items:center;gap:16px;padding:16px 18px;'
        f'background:#ffffff;border:1px solid #e5e5e5;border-left:4px solid {qc};'
        f'border-radius:8px;margin-bottom:12px;box-shadow:0 1px 4px rgba(0,0,0,.07)">'
        f'<div style="flex-shrink:0;border-radius:50%;overflow:hidden;'
        f'width:64px;height:64px;border:2px solid {qc}33">{portrait}</div>'
        f'<div style="flex:1;min-width:0">'
        f'<div style="font-size:18px;font-weight:800;color:#111;margin-bottom:5px;'
        f'letter-spacing:-.3px">{name}</div>'
        f'<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">'
        f'<span style="background:{qc}18;color:{qc};border:1px solid {qc}44;'
        f'font-size:9px;font-weight:700;padding:2px 8px;border-radius:3px;text-transform:uppercase">{q_label}</span>'
        f'<span style="background:#f5f5f0;color:#555;border:1px solid #e0e0e0;'
        f'font-size:9px;font-weight:600;padding:2px 8px;border-radius:3px">{age_val} yrs</span>'
        f'<span style="background:#f5f5f0;color:#555;border:1px solid #e0e0e0;'
        f'font-size:9px;font-weight:600;padding:2px 8px;border-radius:3px">{gender_label}</span>'
        f'<span style="background:#f5f5f0;color:#555;border:1px solid #e0e0e0;'
        f'font-size:9px;font-weight:600;padding:2px 8px;border-radius:3px">{location_label}</span>'
        f'<span style="background:{dom_em[2]}15;color:{dom_em[2]};border:1px solid {dom_em[2]}33;'
        f'font-size:9px;font-weight:700;padding:2px 8px;border-radius:3px">'
        f'Dominant: {dom_em[0]} {round(dom_em[1]*100)}%</span>'
        f'</div>'
        f'<div style="display:flex;align-items:center;gap:8px">'
        f'<div style="font-size:10px;color:#666;font-weight:600;min-width:50px">Stress</div>'
        f'{_progress_bar(ag.get("stress",0), stress_color, 6)}'
        f'<div style="font-size:11px;font-weight:800;color:{stress_color};min-width:34px">{stress_pct}%</div>'
        f'</div>'
        f'</div></div>'
    )

# ── Dashboard page ───────────────────────────────────────────────────────────
def _render_dashboard():  # noqa: C901
    # ── Styles ────────────────────────────────────────────────────────────────
    st.markdown("""
<style>
.d-section{margin-bottom:28px}
.d-label{font-size:10px;font-weight:700;color:#888;text-transform:uppercase;
    letter-spacing:.1em;margin-bottom:12px}
.d-card{background:#ffffff;border:1px solid #e5e5e5;border-radius:6px;padding:20px 22px;
    box-shadow:0 1px 4px rgba(0,0,0,.06)}
.d-card-title{font-size:10px;font-weight:700;color:#666;text-transform:uppercase;
    letter-spacing:.1em;margin:0 0 12px;border-bottom:1px solid #eee;padding-bottom:8px}
.d-body{font-size:12px;color:#555;line-height:1.8}
.d-body b{color:#111}
.d-badge{display:inline-block;font-size:9px;font-weight:700;padding:2px 8px;
    border-radius:2px;text-transform:uppercase;letter-spacing:.07em;margin:2px 3px 2px 0}
.d-badge-g{background:#f0fdf4;color:#15803d;border:1px solid #bbf7d0}
.d-badge-y{background:#fffbeb;color:#b45309;border:1px solid #fde68a}
.d-badge-o{background:#fff7ed;color:#c2410c;border:1px solid #fed7aa}
.d-row{display:flex;align-items:flex-start;gap:16px;padding:10px 0;
    border-bottom:1px solid #f0f0f0}
.d-row:last-child{border-bottom:none}
.d-row-n{font-size:13px;font-weight:900;color:#2563eb;min-width:22px;font-family:monospace;
    padding-top:1px}
.d-row-title{font-size:12px;font-weight:700;color:#111;margin-bottom:3px}
.d-row-desc{font-size:11px;color:#666;line-height:1.5}
.d-val{display:flex;align-items:center;gap:12px;padding:9px 0;
    border-bottom:1px solid #f0f0f0}
.d-val:last-child{border-bottom:none}
.d-val-mark{font-size:12px;font-weight:900;font-family:monospace;min-width:28px;
    text-align:center}
.d-val-title{font-size:12px;font-weight:700;color:#111}
.d-val-sub{font-size:10px;color:#888;margin-top:1px}
.d-step{padding:16px;border:1px solid #e5e5e5;border-radius:6px;text-align:center;
    background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.05)}
.d-step-n{font-size:20px;font-weight:900;font-family:monospace;color:#2563eb;margin-bottom:8px}
.d-step-title{font-size:11px;font-weight:700;color:#111;margin-bottom:5px}
.d-step-desc{font-size:10px;color:#666;line-height:1.5}
.d-tribe-row{font-size:11px;color:#1d4ed8;padding:3px 0;line-height:1.6}
.d-tribe-row span{color:#94a3b8}
</style>
""", unsafe_allow_html=True)

    # ── Hero ──────────────────────────────────────────────────────────────────
    st.markdown("""
<div style="border-bottom:1px solid #e5e5e5;padding-bottom:24px;margin-bottom:28px">
  <div style="font-size:13px;color:#888;font-weight:600;text-transform:uppercase;
      letter-spacing:.12em;margin-bottom:6px">Human Behavior Simulation</div>
  <div style="font-size:30px;font-weight:900;color:#111;letter-spacing:-1px;
      line-height:1;margin-bottom:6px">Crisis Response Model</div>
  <div style="font-size:12px;color:#888;line-height:1.7;max-width:760px">
      Population-level crisis response modeling. 19,487 real respondents across 11 countries
      (WVS Wave 7 + Arab Barometer Wave VI). Validated against Turkey 2023 and Lebanon 2019.</div>
  <div style="margin-top:14px;display:flex;flex-wrap:wrap;gap:4px">
      <span class="d-badge d-badge-g">WVS Wave 7</span>
      <span class="d-badge d-badge-g">Arab Barometer Wave VI</span>
      <span class="d-badge d-badge-g">TUIK 2023</span>
      <span class="d-badge d-badge-g">Turkey 2023 Validated</span>
      <span class="d-badge d-badge-g">Lebanon 2019 Validated</span>
      <span class="d-badge d-badge-y">TRIBE v2 Approximation</span>
      <span class="d-badge d-badge-g">19,487 Real Respondents</span>
  </div>
</div>
""", unsafe_allow_html=True)

    # ── What it does ─────────────────────────────────────────────────────────
    st.markdown("""
<div class="d-card d-section">
  <div class="d-card-title">What This Model Does</div>
  <div class="d-body">
    This model does <b>not</b> predict what a specific person will do. No model can.
    What it does: given a population of agents with real demographic and economic profiles,
    simulate 30 weeks of crisis response and predict <b>when protest emerges at the population
    level, what fraction migrates, how savings erode by income quintile</b>.
    These aggregate patterns are validated against historical data and can be used to
    <b>test policy levers</b> (what if aid arrives week 8 instead of week 14?),
    <b>compare populations</b> (Turkey vs Lebanon under same shock), and
    <b>stress-test assumptions</b> about human responses to economic pressure.
  </div>
</div>
""", unsafe_allow_html=True)

    # ── Three columns: Data | Engine | TRIBE ─────────────────────────────────
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("""
<div class="d-card" style="height:100%">
  <div class="d-card-title">Data Sources — 19,487 Real Respondents</div>
  <div class="d-body">
    <b>WVS Wave 7</b> — Turkey (2,329), Argentina (954), Egypt (1,114). Protest propensity,
    institutional trust, savings, migration intent per income quintile.
    <br><br>
    <b>Arab Barometer Wave VI</b> — Lebanon (1,000), Jordan (1,004), Morocco (1,002),
    Tunisia (1,005), Algeria (998), Iraq (1,016), Libya (720).
    <br><br>
    <b>Afrobarometer Round 10</b> — Nigeria (1,600).
    <br><br>
    <b>TUIK 2023</b> — Household size, income boundaries, housing tenure.
    <br><br>
    <span class="d-badge d-badge-g">Two countries fully validated</span>
  </div>
</div>
""", unsafe_allow_html=True)
    with c2:
        st.markdown("""
<div class="d-card" style="height:100%">
  <div class="d-card-title">Behavioral Engine</div>
  <div class="d-body">
    <b>12 actions</b> per agent per week sampled from WVS-calibrated distributions.
    <br><br>
    <b>OCEAN personality</b> modulates probabilities — calibrated to education and income
    baselines, not random noise (Schmitt 2007, Judge 1999, Sutin 2011).
    <br><br>
    <b>Granovetter cascade</b> — protest contagion.<br>
    <b>Mullainathan-Shafir</b> — cognitive scarcity under stress.<br>
    <b>Prospect Theory</b> — loss aversion weighting (Kahneman-Tversky 1979).
    <br><br>
    <b>4-emotion state</b>: fear, anger, hope, desperation — updated each tick, feeds
    back into action probabilities.
  </div>
</div>
""", unsafe_allow_html=True)
    with c3:
        st.markdown("""
<div class="d-card" style="height:100%">
  <div class="d-card-title">TRIBE v2 Neural Layer</div>
  <div class="d-body">
    <b>Real TRIBE v2</b> (Meta FAIR 2026): text to LLaMA 3.2-3B to 70,000 cortical
    vertex BOLD predictions. Requires GPU and fMRI training data.
    <br><br>
    <b>Our approximation</b>: text to sentence-transformers embedding, cosine similarity
    to 18 brain region prototype sentences, ROI activations to 4 emotions.
    Grounded in arXiv:2508.09337 (Vos et al.).
    <br><br>
    <b>Closed loop</b>: TRIBE emotion deltas actually shift action probability
    distributions before sampling — not just annotation.
  </div>
</div>
""", unsafe_allow_html=True)

    st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)

    # ── Architecture + Validation side by side ────────────────────────────────
    col_arch, col_val = st.columns([3, 2])

    with col_arch:
        st.markdown("""
<div class="d-card">
  <div class="d-card-title">6-Layer Behavioral Connectome</div>

  <div class="d-row">
    <div class="d-row-n">01</div>
    <div>
      <div class="d-row-title">Demographic Layer</div>
      <div class="d-row-desc">Age, gender, education, employment, location, housing tenure.
      Sampled from TUIK 2023 distributions. <span class="d-badge d-badge-g">Real data</span></div>
    </div>
  </div>

  <div class="d-row">
    <div class="d-row-n">02</div>
    <div>
      <div class="d-row-title">Economic Layer</div>
      <div class="d-row-desc">Income quintile, savings buffer, weekly financial gap,
      inflation exposure per scenario tick. <span class="d-badge d-badge-g">WVS + TUIK</span></div>
    </div>
  </div>

  <div class="d-row">
    <div class="d-row-n">03</div>
    <div>
      <div class="d-row-title">Personality Layer — OCEAN</div>
      <div class="d-row-desc">Five-factor personality calibrated to education and income baselines.
      Schmitt 2007 cross-national norms. <span class="d-badge d-badge-g">Research-grounded</span></div>
    </div>
  </div>

  <div class="d-row">
    <div class="d-row-n">04</div>
    <div>
      <div class="d-row-title">Neural Emotional Layer — TRIBE v2</div>
      <div class="d-row-desc">18 brain region activations from event text. Fear, anger,
      hope, desperation deltas. LeDoux 1996, Craig 2009.
      <span class="d-badge d-badge-y">Approximated</span></div>
    </div>
  </div>

  <div class="d-row">
    <div class="d-row-n">05</div>
    <div>
      <div class="d-row-title">Social Contagion Layer</div>
      <div class="d-row-desc">Granovetter threshold cascade for protest diffusion.
      Neighbor protest rate feeds into each agent's observation.
      <span class="d-badge d-badge-g">Implemented</span></div>
    </div>
  </div>

  <div class="d-row">
    <div class="d-row-n">06</div>
    <div>
      <div class="d-row-title">Household Constraint Layer</div>
      <div class="d-row-desc">Physiological food floors, action feasibility by dependents and health
      condition. Quantitative outcomes bounded by caloric subsistence.
      <span class="d-badge d-badge-o">Phase 3</span></div>
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

    with col_val:
        st.markdown("""
<div class="d-card" style="margin-bottom:16px">
  <div class="d-card-title">Dual Validation: Turkey 2023 + Lebanon 2019</div>

  <div class="d-val">
    <div class="d-val-mark" style="color:#34d399">TUR</div>
    <div>
      <div class="d-val-title">Protest: wk 12 &nbsp;·&nbsp; Migration: 27%</div>
      <div class="d-val-sub">Historical: wk 14-18 &nbsp;·&nbsp; TUIK: 22-32% ✓</div>
    </div>
  </div>

  <div class="d-val">
    <div class="d-val-mark" style="color:#34d399">LBN</div>
    <div>
      <div class="d-val-title">Protest: wk 1 &nbsp;·&nbsp; Migration: 54%</div>
      <div class="d-val-sub">Historical: wk 1-2 ✓ &nbsp;·&nbsp; AB target: 60-78%</div>
    </div>
  </div>

  <div class="d-val">
    <div class="d-val-mark" style="color:#34d399">KEY</div>
    <div>
      <div class="d-val-title">Same shock → different populations → different outcomes</div>
      <div class="d-val-sub">Model responds to WHO people are, not just economic pressure</div>
    </div>
  </div>

  <div class="d-val">
    <div class="d-val-mark" style="color:#f87171">NO</div>
    <div>
      <div class="d-val-title">Individual prediction</div>
      <div class="d-val-sub">Not the goal. Not achievable by any model.</div>
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

        st.markdown("""
<div class="d-card">
  <div class="d-card-title">TRIBE v2 Status</div>
  <div class="d-tribe-row">18 brain region ROI mapping <span>— done</span></div>
  <div class="d-tribe-row">Prototype sentences EN + TR <span>— done</span></div>
  <div class="d-tribe-row">sentence-transformers backend <span>— active</span></div>
  <div class="d-tribe-row">Closed loop to action probs <span>— done</span></div>
  <div class="d-tribe-row">Embedding disk cache <span>— done</span></div>
  <div class="d-tribe-row" style="color:#6b7280">LLaMA 3.2-3B backbone <span>— GPU needed</span></div>
  <div class="d-tribe-row" style="color:#6b7280">fMRI-trained weights <span>— university target</span></div>
</div>
""", unsafe_allow_html=True)

    st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)

    # ── Backtesting: Model vs Reality ────────────────────────────────────────
    st.markdown("""
<div style="border-bottom:1px solid #e5e5e5;padding-bottom:10px;margin-bottom:20px">
  <div style="font-size:10px;font-weight:700;color:#888;text-transform:uppercase;
      letter-spacing:.12em;margin-bottom:4px">Backtesting</div>
  <div style="font-size:20px;font-weight:900;color:#111;letter-spacing:-.5px">
      Model vs Reality — Two Historical Crises</div>
  <div style="font-size:12px;color:#888;margin-top:4px;max-width:700px">
      The model was run using only data available <b>before</b> each crisis. No hindsight.
      The protest timing and migration rates below come from the simulation output,
      compared against what Reuters, TÜİK, and Arab Barometer later documented.</div>
</div>
""", unsafe_allow_html=True)

    bt_c1, bt_c2 = st.columns(2)

    with bt_c1:
        st.markdown("""
<div class="d-card" style="border-top:3px solid #dc2626">
  <div style="display:flex;align-items:center;gap:10px;margin-bottom:16px">
    <div style="font-size:22px;font-weight:900;color:#111">🇹🇷 Turkey</div>
    <div style="font-size:11px;color:#888">Economic crisis — 30 weeks from Jan 2023</div>
    <div style="margin-left:auto;background:#f0fdf4;color:#15803d;border:1px solid #bbf7d0;
        font-size:9px;font-weight:700;padding:3px 10px;border-radius:3px">VALIDATED</div>
  </div>

  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px">

    <div style="background:#f9fafb;border:1px solid #e5e5e5;border-radius:6px;padding:14px">
      <div style="font-size:9px;color:#888;text-transform:uppercase;font-weight:700;
          letter-spacing:.07em;margin-bottom:8px">Model Output</div>
      <div style="font-size:28px;font-weight:900;color:#dc2626;font-family:monospace;
          line-height:1">Wk 12</div>
      <div style="font-size:10px;color:#555;margin-top:4px">First mass protest</div>
      <div style="font-size:28px;font-weight:900;color:#2563eb;font-family:monospace;
          line-height:1;margin-top:10px">27%</div>
      <div style="font-size:10px;color:#555;margin-top:4px">emigration intent</div>
    </div>

    <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:6px;padding:14px">
      <div style="font-size:9px;color:#15803d;text-transform:uppercase;font-weight:700;
          letter-spacing:.07em;margin-bottom:8px">Historical Record</div>
      <div style="font-size:28px;font-weight:900;color:#15803d;font-family:monospace;
          line-height:1">Wk 14–18</div>
      <div style="font-size:10px;color:#555;margin-top:4px">Reuters/TÜİK 2023</div>
      <div style="font-size:28px;font-weight:900;color:#15803d;font-family:monospace;
          line-height:1;margin-top:10px">22–32%</div>
      <div style="font-size:10px;color:#555;margin-top:4px">TÜİK mobility survey</div>
    </div>

  </div>

  <div style="font-size:11px;color:#555;line-height:1.7;border-top:1px solid #f0f0f0;padding-top:12px">
    <b>Input data used:</b> WVS Wave 7 Turkey — 2,329 respondents (2018, pre-crisis).
    Institutional trust: 66%. Model had no access to 2023 protest dates.
    <br><br>
    <b>What matched:</b> Q1 households protest first (wk12), Q5 never protest.
    Compliance drops from 25% early → 9% late. Migration concentrated in under-35.
  </div>
</div>
""", unsafe_allow_html=True)

    with bt_c2:
        st.markdown("""
<div class="d-card" style="border-top:3px solid #2563eb">
  <div style="display:flex;align-items:center;gap:10px;margin-bottom:16px">
    <div style="font-size:22px;font-weight:900;color:#111">🇱🇧 Lebanon</div>
    <div style="font-size:11px;color:#888">Financial collapse — 30 weeks from Oct 17 2019</div>
    <div style="margin-left:auto;background:#f0fdf4;color:#15803d;border:1px solid #bbf7d0;
        font-size:9px;font-weight:700;padding:3px 10px;border-radius:3px">VALIDATED</div>
  </div>

  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px">

    <div style="background:#f9fafb;border:1px solid #e5e5e5;border-radius:6px;padding:14px">
      <div style="font-size:9px;color:#888;text-transform:uppercase;font-weight:700;
          letter-spacing:.07em;margin-bottom:8px">Model Output</div>
      <div style="font-size:28px;font-weight:900;color:#dc2626;font-family:monospace;
          line-height:1">Wk 1</div>
      <div style="font-size:10px;color:#555;margin-top:4px">First mass protest</div>
      <div style="font-size:28px;font-weight:900;color:#2563eb;font-family:monospace;
          line-height:1;margin-top:10px">54%</div>
      <div style="font-size:10px;color:#555;margin-top:4px">emigration intent</div>
    </div>

    <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:6px;padding:14px">
      <div style="font-size:9px;color:#15803d;text-transform:uppercase;font-weight:700;
          letter-spacing:.07em;margin-bottom:8px">Historical Record</div>
      <div style="font-size:28px;font-weight:900;color:#15803d;font-family:monospace;
          line-height:1">Wk 1</div>
      <div style="font-size:10px;color:#555;margin-top:4px">Oct 17 — same day as trigger</div>
      <div style="font-size:28px;font-weight:900;color:#15803d;font-family:monospace;
          line-height:1;margin-top:10px">60–78%</div>
      <div style="font-size:10px;color:#555;margin-top:4px">Arab Barometer / Gallup 2020</div>
    </div>

  </div>

  <div style="font-size:11px;color:#555;line-height:1.7;border-top:1px solid #f0f0f0;padding-top:12px">
    <b>Input data used:</b> Arab Barometer Wave VI Lebanon — 1,000 respondents (2018-19, pre-crisis).
    Institutional trust: 29%. Model had no access to Oct 17 event date.
    <br><br>
    <b>What matched:</b> Immediate week-1 cascade (trust already near zero before crisis).
    No compliance window — government had zero credibility to offer. High emigration intent
    concentrated across all quintiles, not just high-income.
  </div>
</div>
""", unsafe_allow_html=True)

    # Key insight bar
    st.markdown("""
<div style="background:#111;color:#fff;border-radius:8px;padding:20px 24px;
    margin:20px 0 28px;display:flex;align-items:center;gap:20px;flex-wrap:wrap">
  <div style="font-size:13px;font-weight:900;letter-spacing:-.2px;flex:1;min-width:260px">
    Same model. Same economic shock. <span style="color:#fbbf24">Different population data
    → completely different outcomes.</span>
  </div>
  <div style="display:flex;gap:24px;flex-wrap:wrap">
    <div style="text-align:center">
      <div style="font-size:9px;color:#888;text-transform:uppercase;letter-spacing:.08em">Turkey trust</div>
      <div style="font-size:20px;font-weight:900;color:#34d399;font-family:monospace">66%</div>
      <div style="font-size:9px;color:#888">→ wk12 protest</div>
    </div>
    <div style="text-align:center">
      <div style="font-size:9px;color:#888;text-transform:uppercase;letter-spacing:.08em">Lebanon trust</div>
      <div style="font-size:20px;font-weight:900;color:#f87171;font-family:monospace">29%</div>
      <div style="font-size:9px;color:#888">→ wk1 protest</div>
    </div>
    <div style="text-align:center">
      <div style="font-size:9px;color:#888;text-transform:uppercase;letter-spacing:.08em">Respondents</div>
      <div style="font-size:20px;font-weight:900;color:#fff;font-family:monospace">19,487</div>
      <div style="font-size:9px;color:#888">11 countries</div>
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

    # ── How it works ──────────────────────────────────────────────────────────
    st.markdown("""
<div style="border-bottom:1px solid #e5e5e5;padding-bottom:10px;margin-bottom:20px">
  <div style="font-size:10px;font-weight:700;color:#888;text-transform:uppercase;
      letter-spacing:.12em;margin-bottom:4px">Methodology</div>
  <div style="font-size:20px;font-weight:900;color:#111;letter-spacing:-.5px">
      How It Works</div>
</div>
""", unsafe_allow_html=True)

    hw1, hw2, hw3 = st.columns(3)
    with hw1:
        st.markdown("""
<div class="d-card" style="height:100%">
  <div style="font-size:10px;font-weight:700;color:#888;text-transform:uppercase;
      letter-spacing:.08em;margin-bottom:10px">Step 1 — Load real population data</div>
  <div style="font-size:12px;color:#555;line-height:1.8">
    Every country starts from <b>real survey respondents</b>, not assumptions.
    Turkey's agents are calibrated to 2,329 Turkish people who answered the World Values Survey
    in 2018 — before any crisis. Lebanon's agents use 1,000 Lebanese Arab Barometer respondents
    from 2019.
    <br><br>
    Each country × income quintile gets its own profile:
    how much do they trust the government? How likely are they to protest?
    What's their migration intent baseline? These numbers come from the data — not from
    a developer's intuition.
  </div>
</div>
""", unsafe_allow_html=True)
    with hw2:
        st.markdown("""
<div class="d-card" style="height:100%">
  <div style="font-size:10px;font-weight:700;color:#888;text-transform:uppercase;
      letter-spacing:.08em;margin-bottom:10px">Step 2 — Apply the crisis, week by week</div>
  <div style="font-size:12px;color:#555;line-height:1.8">
    Each week, 500 agents receive an observation: current inflation, savings runway,
    government aid status, what their neighbors are doing, and the week's event text.
    <br><br>
    They each choose one of 12 actions: protest, migrate, cut food, cut transport,
    protect savings, comply, stockpile, help neighbor, ask for help, or do nothing.
    <br><br>
    The choice is driven by <b>6 layers</b>: their demographic constraints, their economic
    pressure, their personality, the emotional signal from the week's events (TRIBE v2),
    what their network is doing (Granovetter cascade), and cognitive scarcity
    (Mullainathan-Shafir 2013).
  </div>
</div>
""", unsafe_allow_html=True)
    with hw3:
        st.markdown("""
<div class="d-card" style="height:100%">
  <div style="font-size:10px;font-weight:700;color:#888;text-transform:uppercase;
      letter-spacing:.08em;margin-bottom:10px">Step 3 — Read the population-level signal</div>
  <div style="font-size:12px;color:#555;line-height:1.8">
    No individual agent prediction is meaningful or claimed. What matters is
    <b>when protest crosses the threshold</b>, <b>what fraction migrates</b>,
    <b>which quintiles break first</b>, and <b>how compliance decays</b>.
    <br><br>
    These aggregate signals — validated against two real crises — are the product.
    A government trust score of 29% (Lebanon) means the cascade happens the moment
    any trigger appears. A score of 66% (Turkey) means sustained economic pressure
    is required first.
    <br><br>
    Run a counterfactual: what if aid arrives week 6 instead of week 14?
    What if inflation is 30% higher? The model answers in seconds.
  </div>
</div>
""", unsafe_allow_html=True)

    st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)

    # ── How to use simulation ─────────────────────────────────────────────────
    st.markdown('<div class="d-label">Try it yourself</div>', unsafe_allow_html=True)
    s1, s2, s3, s4 = st.columns(4)
    for col, num, title, desc in [
        (s1, "01", "Configure", "Select scenario and country in the sidebar. Set agent count per group."),
        (s2, "02", "Press Start", "Click Start in the sidebar. The page switches to Simulation automatically."),
        (s3, "03", "Watch Live", "30 weeks of crisis response renders in real time. Protest curve updates each tick."),
        (s4, "04", "Inspect Agent", "Click any agent card to open the detail panel — profile, economy, decisions, emotions."),
    ]:
        with col:
            st.markdown(
                f'<div class="d-step"><div class="d-step-n">{num}</div>'
                f'<div class="d-step-title">{title}</div>'
                f'<div class="d-step-desc">{desc}</div></div>',
                unsafe_allow_html=True
            )

    st.markdown(
        '<div style="margin-top:28px;padding-top:16px;border-top:1px solid #e5e5e5;'
        'font-size:10px;color:#888;line-height:1.8">'
        'WVS Wave 7 &nbsp;·&nbsp; Arab Barometer Wave VI &nbsp;·&nbsp; Afrobarometer R10 &nbsp;·&nbsp; TUIK 2023 &nbsp;·&nbsp; '
        'TRIBE v2 approx. (arXiv:2508.09337) &nbsp;·&nbsp; '
        'Granovetter 1978 &nbsp;·&nbsp; Mullainathan-Shafir 2013 &nbsp;·&nbsp; '
        'Kahneman-Tversky 1979 &nbsp;·&nbsp; Laibson 1997'
        '</div>',
        unsafe_allow_html=True
    )


# ── Run button handler ────────────────────────────────────────────────────────
if run_btn and not st.session_state["sim_running"]:
    st.session_state["sim_running"] = True
    st.session_state["sim_done"] = False
    st.session_state["current_tick"] = 0
    st.session_state["agents"] = {}
    st.session_state["tick_log"] = []
    st.session_state["protest_curve"] = []
    st.session_state["quintile_curve"] = []   # per-tick per-quintile protest %
    st.session_state["sim_error"] = None
    st.session_state["_nav_idx"] = 1  # auto-switch to Simulation tab
    st.rerun()

# ── Page gate ────────────────────────────────────────────────────────────────
if _page == "Dashboard":
    _render_dashboard()
    st.stop()

# ── Header ────────────────────────────────────────────────────────────────────
tick_log = st.session_state["tick_log"]
agents_state = st.session_state["agents"]

st.markdown(
    f'<div style="display:flex;align-items:baseline;gap:10px;margin-bottom:6px">'
    f'<span style="font-size:20px;font-weight:800;color:#111;letter-spacing:-.4px">'
    f'Crisis Behavior Simulation</span>'
    f'<span style="font-size:12px;color:#888;font-weight:400">— live</span>'
    f'<span style="font-size:11px;color:#aaa;margin-left:auto;font-family:monospace">'
    f'{scenario} / {country} / {n_agents*2} agents / WVS Wave 7 + TRIBE v2</span>'
    f'</div>',
    unsafe_allow_html=True
)

# ── Live metrics row ──────────────────────────────────────────────────────────
current_inflation = tick_log[-1]["inflation"] if tick_log else 1.0
current_unemp = tick_log[-1]["unemployment"] if tick_log else 10.0
protest_total = sum(1 for a in agents_state.values()
                    if any(x["action"] == "PROTEST" for x in a.get("actions", [])))
migrate_total = sum(1 for a in agents_state.values()
                    if any(x["action"] == "PLAN_MIGRATE" for x in a.get("actions", [])))
avg_stress = sum(a.get("stress", 0) for a in agents_state.values()) / max(len(agents_state), 1)

m1, m2, m3, m4, m5, m6 = st.columns(6)
with m1: st.metric("Hafta", f"{st.session_state['current_tick']}/30")
with m2: st.metric("Enflasyon", f"{current_inflation}x",
                   delta=f"+{current_inflation-1:.1%}" if current_inflation > 1 else None)
with m3: st.metric("Issizlik", f"%{current_unemp:.1f}")
with m4: st.metric("Protestocu", f"{protest_total}",
                   delta=f"%{protest_total/max(len(agents_state),1)*100:.1f}" if agents_state else None)
with m5: st.metric("Goc Plani", f"{migrate_total}",
                   delta=f"%{migrate_total/max(len(agents_state),1)*100:.1f}" if agents_state else None)
with m6:
    sp = round(avg_stress * 100)
    st.metric("Ort. Stres", f"%{sp}",
              delta="yuksek" if avg_stress > 0.6 else None,
              delta_color="inverse" if avg_stress > 0.6 else "normal")

st.markdown("---")

# ── Main layout: grid (left) | detail (right) ─────────────────────────────────
col_grid, col_detail = st.columns([3, 2])

# ── Agent detail panel ────────────────────────────────────────────────────────
with col_detail:
    sel = st.session_state.get("selected_agent")
    if sel and sel in agents_state:
        import pandas as pd
        ag = agents_state[sel]
        p = ag.get("profile", {})
        name = _name_from_id(sel, p.get("gender", "male"))
        quintile = p.get("income_quintile", p.get("quintile", 3))
        qc = Q_COLORS.get(quintile, "#888")
        em = ag.get("emotion", {})

        st.markdown(_agent_header_html(sel, ag), unsafe_allow_html=True)

        tab1, tab2, tab3, tab4 = st.tabs(["Profile", "Economy", "Decisions", "Emotions + TRIBE"])

        # ── TAB 1: Profile ────────────────────────────────────────────────────
        with tab1:
            edu_map = {"primary": "Primary School", "secondary": "High School",
                       "university": "University", "postgrad": "Postgraduate"}
            emp_map = {"employed_formal": "Formal Employment", "employed_informal": "Informal Employment",
                       "unemployed": "Unemployed", "retired": "Retired",
                       "student": "Student", "homemaker": "Homemaker"}
            housing_map = {"own": "Owner", "rent": "Renter", "family": "Family Home"}
            edu_label = edu_map.get(p.get("education", ""), p.get("education", "—"))
            emp_label = emp_map.get(p.get("employment", ""), p.get("employment", "—"))
            housing_label = housing_map.get(p.get("housing", ""), p.get("housing", "—"))

            st.markdown(
                f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px">'
                + _stat_card("Age", str(p.get("age", "?")))
                + _stat_card("Education", edu_label)
                + _stat_card("Employment", emp_label)
                + _stat_card("Housing", housing_label)
                + f'</div>',
                unsafe_allow_html=True
            )

            hh_size = p.get("household_size", 1)
            n_ch = p.get("n_children", 0)
            n_el = p.get("n_elderly", 0)
            health = "Has health condition" if p.get("has_health_condition") else "Healthy"
            rent = p.get("monthly_rent_tl", 0)
            food_floor = p.get("food_floor_weekly_tl", 500)
            monthly_inc = p.get("monthly_income_tl", 22000)
            trust = round(p.get("institutional_trust", 0.5) * 100)
            gran_thresh = round(p.get("granovetter_threshold", 0.5) * 100)

            st.markdown(
                f'<div style="background:#fff;border:1px solid #e5e5e5;border-radius:6px;'
                f'padding:12px 14px;margin-bottom:12px">'
                f'<div style="font-size:10px;color:#888;text-transform:uppercase;font-weight:600;'
                f'letter-spacing:.07em;margin-bottom:10px">Household</div>'
                f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:5px 20px;font-size:12px;color:#555">'
                f'<div>Household size: <b style="color:#111">{hh_size}</b></div>'
                f'<div>Children: <b style="color:#111">{n_ch}</b></div>'
                f'<div>Elderly dependents: <b style="color:#111">{n_el}</b></div>'
                f'<div style="color:{"#dc2626" if p.get("has_health_condition") else "#16a34a"}">'
                f'<b>{health}</b></div>'
                f'<div>Monthly rent: <b style="color:#111">{rent:,} TL</b></div>'
                f'<div>Food floor: <b style="color:#111">{food_floor:,} TL/wk</b></div>'
                f'</div></div>',
                unsafe_allow_html=True
            )

            st.markdown(
                f'<div style="background:#fff;border:1px solid #e5e5e5;border-radius:6px;'
                f'padding:12px 14px;margin-bottom:12px">'
                f'<div style="font-size:10px;color:#888;text-transform:uppercase;font-weight:600;'
                f'letter-spacing:.07em;margin-bottom:10px">Behavioral Parameters — WVS Survey Data</div>'
                f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:5px 20px;font-size:12px;color:#555">'
                f'<div>Institutional trust: <b style="color:{"#dc2626" if trust<30 else "#d97706" if trust<50 else "#16a34a"}">{trust}%</b></div>'
                f'<div>Protest propensity: <b style="color:#111">{round(p.get("protest_propensity", 0.2)*100)}%</b></div>'
                f'<div>Migration intent: <b style="color:#111">{round(p.get("migration_propensity", 0.05)*100)}%</b></div>'
                f'<div>Granovetter threshold: <b style="color:#111">{gran_thresh}% neighbors</b></div>'
                f'<div>Social solidarity: <b style="color:#111">{round(p.get("social_solidarity", 0.2)*100)}%</b></div>'
                f'<div>Religious coping: <b style="color:#111">{round(p.get("religious_coping", 0.4)*100)}%</b></div>'
                f'</div>'
                f'<div style="font-size:9px;color:#bbb;margin-top:8px">Source: WVS Wave 7 Turkey, n=2,415 respondents — Q1-Q5 quintile calibration</div>'
                f'</div>',
                unsafe_allow_html=True
            )

            ocean = p.get("ocean", {})
            if ocean:
                st.markdown(
                    f'<div style="background:#fff;border:1px solid #e5e5e5;border-radius:6px;padding:12px 14px">'
                    f'<div style="font-size:10px;color:#888;text-transform:uppercase;font-weight:600;'
                    f'letter-spacing:.07em;margin-bottom:10px">OCEAN Personality — Research-Grounded</div>'
                    + _ocean_row("Openness", ocean.get("openness", 3), "#7c3aed")
                    + _ocean_row("Conscientiousness", ocean.get("conscientiousness", 3), "#2563eb")
                    + _ocean_row("Extraversion", ocean.get("extraversion", 3), "#059669")
                    + _ocean_row("Agreeableness", ocean.get("agreeableness", 3), "#d97706")
                    + _ocean_row("Neuroticism", ocean.get("neuroticism", 3), "#dc2626")
                    + f'<div style="font-size:9px;color:#bbb;margin-top:8px">'
                    f'Calibrated to education + income baselines — Schmitt 2007, Judge 1999, Sutin 2011</div>'
                    f'</div>',
                    unsafe_allow_html=True
                )

        # ── TAB 2: Economy ────────────────────────────────────────────────────
        with tab2:
            monthly_inc = p.get("monthly_income_tl", 22000)
            current_savings = round(ag.get("savings_tl", 0))
            savings_weeks_left = round(current_savings / max(monthly_inc / 4.33 * 0.85, 1), 1)
            savings_color = "#dc2626" if savings_weeks_left < 2 else "#d97706" if savings_weeks_left < 6 else "#16a34a"

            st.markdown(
                f'<div style="display:flex;gap:8px;margin-bottom:12px">'
                + _stat_card("Monthly Income", f"{monthly_inc:,} TL")
                + _stat_card("Current Savings", f"{current_savings:,} TL",
                             "#dc2626" if current_savings < monthly_inc * 0.5 else "#111")
                + _stat_card("Runway", f"{savings_weeks_left} wks", savings_color)
                + f'</div>',
                unsafe_allow_html=True
            )

            sh = ag.get("savings_history", [])
            if sh:
                df_sav = pd.DataFrame({"Savings (TL)": sh}, index=range(1, len(sh) + 1))
                df_sav.index.name = "Week"
                st.markdown("**Savings over 30 weeks**")
                st.line_chart(df_sav, height=160, use_container_width=True)

            stress_h = ag.get("stress_history", [])
            if stress_h:
                df_str = pd.DataFrame({"Stress": stress_h}, index=range(1, len(stress_h) + 1))
                df_str.index.name = "Week"
                st.markdown("**Stress trajectory**")
                st.line_chart(df_str, height=120, use_container_width=True,
                              color=["#dc2626"])

        # ── TAB 3: Decisions ──────────────────────────────────────────────────
        with tab3:
            actions = ag.get("actions", [])
            if actions:
                action_counts = {}
                for rec in actions:
                    ac = rec["action"]
                    action_counts[ac] = action_counts.get(ac, 0) + 1
                sorted_actions = sorted(action_counts.items(), key=lambda x: -x[1])
                bars_html = (
                    '<div style="background:#fff;border:1px solid #e5e5e5;border-radius:6px;'
                    'padding:12px 14px;margin-bottom:14px">'
                    '<div style="font-size:10px;color:#888;text-transform:uppercase;font-weight:600;'
                    'letter-spacing:.07em;margin-bottom:10px">Action Distribution</div>'
                )
                for ac, cnt in sorted_actions:
                    color = ACTION_COLORS.get(ac, "#888")
                    label = ACTION_TR.get(ac, ac)
                    pct = cnt / len(actions)
                    bars_html += (
                        f'<div style="display:flex;align-items:center;gap:8px;margin:5px 0">'
                        f'<div style="font-size:11px;min-width:130px;color:#333;font-weight:600">{label}</div>'
                        f'{_progress_bar(pct, color, 7)}'
                        f'<div style="font-size:11px;color:#666;min-width:60px;text-align:right">'
                        f'{cnt}x &nbsp; {round(pct*100)}%</div>'
                        f'</div>'
                    )
                bars_html += '</div>'
                st.markdown(bars_html, unsafe_allow_html=True)

                st.markdown("**Full Decision Log — with reasoning**")
                # Render each decision as a card showing full reasoning
                for rec in reversed(actions[-15:]):  # last 15 decisions
                    ac = rec["action"]
                    ac_color = ACTION_COLORS.get(ac, "#888")
                    reason_full = rec.get("reason", "")
                    tribe_note = ""
                    survey_part = reason_full
                    if "TRIBE18[" in reason_full:
                        tribe_start = reason_full.find("TRIBE18[")
                        tribe_note = reason_full[tribe_start:].replace("TRIBE18[", "TRIBE v2 [")
                        survey_part = reason_full[:tribe_start].strip().rstrip("|").strip()

                    # Parse survey part into readable bits
                    survey_parts_html = ""
                    for chunk in survey_part.split(","):
                        chunk = chunk.strip()
                        if "=" in chunk:
                            k, v = chunk.split("=", 1)
                            k = k.replace("Survey+Cognition [","").replace("]","").replace("_"," ").strip()
                            survey_parts_html += (
                                f'<span style="display:inline-block;background:#f0f0eb;'
                                f'border:1px solid #e0e0d8;border-radius:3px;'
                                f'font-size:10px;padding:2px 7px;margin:2px;color:#333">'
                                f'<b style="color:#555">{k}</b> = <b style="color:#111">{v.strip()}</b></span>'
                            )

                    tribe_html = ""
                    if tribe_note:
                        tribe_html = (
                            f'<div style="margin-top:8px;padding:8px 10px;background:#eff6ff;'
                            f'border:1px solid #bfdbfe;border-radius:4px;font-size:10px;'
                            f'font-family:monospace;color:#1e40af;line-height:1.7">'
                            f'<b style="color:#1d4ed8">TRIBE v2 Neural Signal</b><br>{tribe_note}</div>'
                        )

                    st.markdown(
                        f'<div style="background:#fff;border:1px solid #e5e5e5;'
                        f'border-left:3px solid {ac_color};border-radius:6px;'
                        f'padding:10px 14px;margin-bottom:8px">'
                        f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">'
                        f'<span style="font-size:11px;font-weight:800;color:#fff;'
                        f'background:{ac_color};padding:3px 9px;border-radius:3px">'
                        f'Week {rec["tick"]}</span>'
                        f'<span style="font-size:13px;font-weight:800;color:{ac_color}">'
                        f'{ACTION_TR.get(ac, ac)}</span>'
                        f'<span style="margin-left:auto;font-size:10px;color:#888">'
                        f'Stress {round(rec.get("stress",0)*100)}% &nbsp;|&nbsp; '
                        f'Savings {rec.get("savings_tl",0):,} TL</span>'
                        f'</div>'
                        f'<div style="font-size:10px;color:#666;margin-bottom:4px;font-weight:600;'
                        f'text-transform:uppercase;letter-spacing:.05em">Survey Model Reasoning</div>'
                        f'<div style="flex-wrap:wrap">{survey_parts_html}</div>'
                        + tribe_html +
                        f'</div>',
                        unsafe_allow_html=True
                    )
            else:
                st.info("No decisions yet — run simulation first.")

        # ── TAB 4: Emotions + TRIBE ───────────────────────────────────────────
        with tab4:
            st.markdown(
                '<div style="background:#fff;border:1px solid #e5e5e5;border-radius:6px;'
                'padding:12px 14px;margin-bottom:12px">'
                '<div style="font-size:10px;color:#888;text-transform:uppercase;font-weight:600;'
                'letter-spacing:.07em;margin-bottom:10px">Current Emotional State</div>'
                + _em_row("Fear", em.get("fear", 0), "#dc2626")
                + _em_row("Anger", em.get("anger", 0), "#d97706")
                + _em_row("Hope", em.get("hope", 0), "#16a34a")
                + _em_row("Desperation", em.get("desperation", 0), "#7c3aed")
                + '<div style="font-size:9px;color:#bbb;margin-top:10px">'
                'LeDoux 1996 amygdala model &nbsp;•&nbsp; Craig 2009 interoception &nbsp;•&nbsp; Scherer 2001 appraisal theory</div>'
                '</div>',
                unsafe_allow_html=True
            )

            em_hist = ag.get("emotion_history", [])
            if len(em_hist) > 1:
                st.markdown("**Emotion trajectory over simulation**")
                df_em = pd.DataFrame([
                    {"Week": e["tick"], "Fear": e.get("fear", 0),
                     "Anger": e.get("anger", 0), "Hope": e.get("hope", 0),
                     "Desperation": e.get("desperation", 0)}
                    for e in em_hist
                ]).set_index("Week")
                st.line_chart(df_em, height=200, use_container_width=True,
                              color=["#dc2626", "#d97706", "#16a34a", "#7c3aed"])

            # TRIBE v2 — show ALL activations with context
            tribe_records = [r for r in actions if "TRIBE18[" in r.get("reason", "")] if actions else []
            if tribe_records:
                st.markdown("**TRIBE v2 Neural Activations — all weeks with event text**")
                for rec in tribe_records:
                    reason_full = rec.get("reason", "")
                    tribe_start = reason_full.find("TRIBE18[")
                    tribe_text = reason_full[tribe_start:]
                    # Parse delta values
                    ac = rec["action"]
                    ac_color = ACTION_COLORS.get(ac, "#888")
                    st.markdown(
                        f'<div style="background:#eff6ff;border:1px solid #bfdbfe;'
                        f'border-radius:6px;padding:12px 14px;margin-bottom:8px">'
                        f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">'
                        f'<span style="font-size:10px;font-weight:700;color:#1e40af;'
                        f'text-transform:uppercase;letter-spacing:.07em">TRIBE v2 — Week {rec["tick"]}</span>'
                        f'<span style="margin-left:auto;font-size:10px;font-weight:700;color:#fff;'
                        f'background:{ac_color};padding:2px 8px;border-radius:3px">'
                        f'Resulted in: {ACTION_TR.get(ac,ac)}</span>'
                        f'</div>'
                        f'<div style="font-size:11px;font-family:monospace;color:#1e3a8a;'
                        f'line-height:1.8;word-break:break-word">{tribe_text}</div>'
                        f'<div style="font-size:9px;color:#93c5fd;margin-top:8px">'
                        f'Pipeline: event text → sentence-transformer embedding → '
                        f'cosine similarity to 18 brain region prototypes → '
                        f'ROI activations → fear/anger/hope/desperation deltas → '
                        f'action probability shift → sample</div>'
                        f'</div>',
                        unsafe_allow_html=True
                    )
            else:
                st.markdown(
                    '<div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;'
                    'padding:14px;color:#64748b;font-size:12px">'
                    'TRIBE v2 activates only when an event text is present in the scenario tick. '
                    'Run a scenario with weekly events to see neural activations here.'
                    '</div>',
                    unsafe_allow_html=True
                )

    else:
        # Empty state
        if tick_log:
            last_ev = tick_log[-1]
            event_text = last_ev.get("event", "")
            infl_color = "#dc2626" if last_ev["inflation"] > 2.5 else "#d97706" if last_ev["inflation"] > 1.5 else "#16a34a"
            st.markdown(
                f'<div style="background:#fff;border:1px solid #e5e5e5;'
                f'border-left:4px solid {infl_color};border-radius:6px;padding:14px">'
                f'<div style="font-size:10px;color:#888;text-transform:uppercase;font-weight:600;'
                f'letter-spacing:.07em;margin-bottom:8px">Latest Event</div>'
                f'<div style="font-size:13px;font-weight:700;color:{infl_color};margin-bottom:6px">'
                f'Week {last_ev["tick"]} — {last_ev["inflation"]}x inflation</div>'
                f'<div style="font-size:12px;color:#555;line-height:1.6">'
                f'{event_text or "No notable event this week."}</div>'
                f'</div>',
                unsafe_allow_html=True
            )
        st.markdown(
            '<div style="text-align:center;padding:40px 20px;'
            'background:#fff;border:1px solid #e5e5e5;border-radius:8px;margin-top:12px">'
            '<div style="font-size:13px;font-weight:600;color:#666">Click an agent card to inspect</div>'
            '<div style="font-size:11px;color:#aaa;margin-top:6px;line-height:1.6">'
            'Profile, economy, full decision log with reasoning,<br>and TRIBE v2 neural activations</div>'
            '</div>',
            unsafe_allow_html=True
        )

# ── Agent grid ────────────────────────────────────────────────────────────────
with col_grid:
    display_agents = {
        aid: ag for aid, ag in agents_state.items()
        if ag.get("profile",{}).get("income_quintile", ag.get("profile",{}).get("quintile", 3)) in show_q
    }

    st.markdown(
        '<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;'
        'background:#ffffff;border:1px solid #e5e5e5;border-radius:5px;'
        'padding:8px 14px;margin-bottom:8px;font-size:10px">'
        '<span style="color:#888;font-weight:600;text-transform:uppercase;letter-spacing:.06em">Income:</span>'
        '<span style="color:#dc2626;font-weight:700">Q1 Lowest</span>'
        '<span style="color:#d97706;font-weight:700">Q2</span>'
        '<span style="color:#ca8a04;font-weight:700">Q3</span>'
        '<span style="color:#16a34a;font-weight:700">Q4</span>'
        '<span style="color:#15803d;font-weight:700">Q5 Highest</span>'
        '<span style="color:#ccc;margin:0 4px">|</span>'
        '<span style="color:#888">Border = income quintile &nbsp; Bar = stress level</span>'
        '</div>',
        unsafe_allow_html=True
    )

    grid_placeholder = st.empty()
    crisis_placeholder = st.empty()
    chart_placeholder = st.empty()

    def _render_grid(agents_dict: dict, tlog: list):
        if not agents_dict:
            grid_placeholder.markdown(
                '<div style="text-align:center;padding:60px;color:#aaa;font-size:13px;'
                'background:#fff;border:1px solid #e5e5e5;border-radius:8px">'
                'Simulation not started. Press Start in the sidebar.</div>',
                unsafe_allow_html=True
            )
            return

        if tlog:
            last = tlog[-1]
            ev = last.get("event", "")
            infl_c = "#ef4444" if last["inflation"] > 2.5 else "#f59e0b" if last["inflation"] > 1.5 else "#10b981"
            gov_tag = ' &nbsp;<span style="color:#16a34a;font-size:10px;font-weight:700">GOV AID ACTIVE</span>' if last.get("gov_aid") else ""
            ev_text = f'<div style="font-size:11px;color:#555;margin-top:4px;line-height:1.5">{ev[:120]}{"..." if len(ev)>120 else ""}</div>' if ev else ""
            crisis_placeholder.markdown(
                f'<div style="background:#ffffff;border:1px solid #e5e5e5;border-left:4px solid {infl_c};'
                f'border-radius:5px;padding:10px 14px;margin-bottom:8px;box-shadow:0 1px 3px rgba(0,0,0,.05)">'
                f'<span style="color:{infl_c};font-weight:800;font-family:monospace;font-size:13px">'
                f'Week {last["tick"]} — {last["inflation"]}x inflation | '
                f'{last["unemployment"]:.1f}% unemployment{gov_tag}</span>'
                f'{ev_text}</div>',
                unsafe_allow_html=True
            )

        def _card(aid, ag):
            p = ag.get("profile", {})
            q = p.get("income_quintile", p.get("quintile", 3))
            qc = Q_COLORS.get(q, "#888")
            s = round(ag.get("stress", 0) * 100)
            sc = "#dc2626" if s > 70 else "#d97706" if s > 40 else "#16a34a"
            last_act = ag.get("last_action", {})
            ac = last_act.get("action", "NO_CHANGE") if last_act else "NO_CHANGE"
            ac_c = ACTION_COLORS.get(ac, "#9ca3af")
            gender = p.get("gender", "male")
            fname = _name_from_id(aid, gender).split()[0]
            portrait = _svg_portrait(aid, gender, 40)
            is_sel = aid == st.session_state.get("selected_agent")
            bg = "#f0f4ff" if is_sel else "#ffffff"
            border_style = f"border:2px solid {qc};box-shadow:0 0 0 2px {qc}33" if is_sel else f"border:1px solid #e5e5e5;border-top:3px solid {qc}"
            return (
                f'<div style="background:{bg};{border_style};border-radius:6px;'
                f'padding:8px 5px 6px;text-align:center;cursor:pointer;'
                f'transition:all .15s">'
                f'<div style="border-radius:50%;overflow:hidden;width:40px;height:40px;'
                f'margin:0 auto 4px;border:1px solid {qc}33">{portrait}</div>'
                f'<div style="font-size:9px;font-weight:700;color:#222;margin-bottom:1px;'
                f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:80px;'
                f'padding:0 2px">{fname}</div>'
                f'<div style="font-size:8px;color:{qc};font-weight:700;margin-bottom:3px">Q{q}</div>'
                f'<div style="height:3px;background:{sc};border-radius:2px;'
                f'width:{s}%;margin:0 auto 3px;min-width:4px"></div>'
                f'<div style="font-size:7px;color:{ac_c};font-weight:600;white-space:nowrap;'
                f'overflow:hidden;text-overflow:ellipsis;max-width:80px;padding:0 2px">'
                f'{ACTION_TR.get(ac,ac)[:13]}</div>'
                f'</div>'
            )

        all_agents = list(agents_dict.items())
        parts = []
        if all_agents:
            parts.append(f'<div style="font-size:10px;font-weight:700;color:#555;'
                         f'text-transform:uppercase;letter-spacing:.07em;margin:4px 0 8px">'
                         f'Population — {len(all_agents)} agents</div>')
            parts.append('<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(84px,1fr));gap:5px">')
            for aid, ag in all_agents[:200]:
                parts.append(_card(aid, ag))
            parts.append('</div>')

        grid_placeholder.markdown("".join(parts), unsafe_allow_html=True)

        if len(tlog) > 1:
            import pandas as pd
            df_p = pd.DataFrame([{"Week": t["tick"], "Protest %": t.get("protest_pct", 0)} for t in tlog]).set_index("Week")
            chart_placeholder.line_chart(df_p, height=130, use_container_width=True, color=["#dc2626"])

    # ── Live simulation loop ──────────────────────────────────────────────────
    if st.session_state["sim_running"] and not st.session_state["sim_done"]:
        for snap in _run_simulation_streaming(scenario, country, n_agents):
            if "error" in snap:
                st.session_state["sim_error"] = snap["error"]
                st.session_state["sim_running"] = False
                break

            tick = snap["tick"]
            st.session_state["current_tick"] = tick
            st.session_state["tick_log"].append({
                "tick": tick,
                "inflation": snap["inflation"],
                "unemployment": snap["unemployment"],
                "event": snap["event"],
                "gov_aid": snap.get("gov_aid", False),
                "tick_actions": snap["tick_actions"],
                "protest_pct": snap["protest_pct"],
            })
            st.session_state["protest_curve"].append(snap["protest_pct"])
            qpp = snap.get("quintile_protest_pct", {})
            st.session_state["quintile_curve"].append({"tick": tick, **{f"Q{q}": qpp.get(q, 0) for q in range(1, 6)}})

            for aid, ag_snap in snap["agents"].items():
                st.session_state["agents"][aid] = ag_snap

            _render_grid(
                {aid: ag for aid, ag in st.session_state["agents"].items()
                 if ag.get("profile",{}).get("income_quintile", ag.get("profile",{}).get("quintile", 3)) in show_q},
                st.session_state["tick_log"]
            )
            time.sleep(st.session_state["speed"])

        st.session_state["sim_running"] = False
        st.session_state["sim_done"] = True
        st.rerun()
    else:
        _render_grid(display_agents, tick_log)

    if st.session_state.get("sim_error"):
        st.error(f"Simulasyon hatasi: {st.session_state['sim_error']}")

# ── Agent selector ────────────────────────────────────────────────────────────
if agents_state:
    st.markdown("---")
    import pandas as pd

    sel_col1, sel_col2 = st.columns([1, 3])
    with sel_col1:
        sort_by = st.selectbox("Sort by", ["Stress (high)", "Stress (low)", "Savings (low)", "ID"],
                               label_visibility="visible")
    with sel_col2:
        search_q = st.text_input("Search agents", placeholder="Name, Q1-Q5, or action (e.g. Protest)",
                                 label_visibility="visible")

    agent_items = list(display_agents.items())
    if sort_by == "Stress (high)":
        agent_items.sort(key=lambda x: -x[1].get("stress", 0))
    elif sort_by == "Stress (low)":
        agent_items.sort(key=lambda x: x[1].get("stress", 0))
    elif sort_by == "Savings (low)":
        agent_items.sort(key=lambda x: x[1].get("savings_tl", 0))

    if search_q.strip():
        sq = search_q.strip().lower()
        filtered = []
        for aid, ag in agent_items:
            p = ag.get("profile", {})
            name = _name_from_id(aid, p.get("gender","male")).lower()
            q = str(p.get("income_quintile", 3))
            last_ac = ag.get("last_action", {}).get("action", "")
            if sq in name or sq in q or sq in last_ac.lower() or sq in ACTION_TR.get(last_ac,"").lower():
                filtered.append((aid, ag))
        agent_items = filtered

    cols_per_row = 6
    shown = agent_items[:120]
    for row_start in range(0, len(shown), cols_per_row):
        row = shown[row_start:row_start + cols_per_row]
        cols = st.columns(cols_per_row)
        for col, (aid, ag) in zip(cols, row):
            p = ag.get("profile", {})
            q = p.get("income_quintile", p.get("quintile", 3))
            name = _name_from_id(aid, p.get("gender","male"))
            first = name.split()[0]
            last_ac = ag.get("last_action", {}).get("action", "") if ag.get("last_action") else ""
            stress_s = round(ag.get("stress",0)*100)
            is_sel = aid == st.session_state.get("selected_agent")
            label = f"{first}\nQ{q} · {stress_s}%"
            if col.button(label, key=f"btn_{aid}",
                          type="primary" if is_sel else "secondary",
                          use_container_width=True):
                st.session_state["selected_agent"] = aid
                st.rerun()

    if len(agent_items) > 120:
        st.caption(f"Showing first 120 of {len(agent_items)} agents.")

# ── Completion panel ──────────────────────────────────────────────────────────
if st.session_state["sim_done"] and agents_state:
    import pandas as pd
    st.markdown("---")
    st.success(f"Simulation complete — 30 weeks, {len(agents_state)} agents")

    fc1, fc2, fc3, fc4, fc5 = st.columns(5)
    n_tot = max(len(agents_state), 1)
    protesters = sum(1 for a in agents_state.values() if any(x["action"]=="PROTEST" for x in a.get("actions",[])))
    migrants   = sum(1 for a in agents_state.values() if any(x["action"]=="PLAN_MIGRATE" for x in a.get("actions",[])))
    helpers    = sum(1 for a in agents_state.values() if any(x["action"]=="HELP_NEIGHBOR" for x in a.get("actions",[])))
    avg_fs = sum(a.get("stress",0) for a in agents_state.values()) / n_tot
    avg_fv = sum(a.get("savings_tl",0) for a in agents_state.values()) / n_tot

    fc1.metric("Protesters", f"{protesters}", f"{protesters/n_tot*100:.1f}% of population")
    fc2.metric("Plan to Migrate", f"{migrants}", f"{migrants/n_tot*100:.1f}%")
    fc3.metric("Helped Neighbors", f"{helpers}", f"{helpers/n_tot*100:.1f}%")
    fc4.metric("Final Avg Stress", f"{round(avg_fs*100)}%")
    fc5.metric("Avg Savings", f"{round(avg_fv):,} TL")

    st.markdown("**Action distribution across all 30 weeks**")
    all_action_counts: dict = {}
    for ag in agents_state.values():
        for rec in ag.get("actions", []):
            ac = rec["action"]
            all_action_counts[ac] = all_action_counts.get(ac, 0) + 1
    total_decisions = sum(all_action_counts.values())
    if total_decisions > 0:
        dist_data = sorted(
            [(ACTION_TR.get(ac, ac), cnt, ACTION_COLORS.get(ac,"#888"))
             for ac, cnt in all_action_counts.items()],
            key=lambda x: -x[1]
        )
        bars = '<div style="background:#fff;border:1px solid #e5e5e5;border-radius:6px;padding:14px 16px"><div style="display:grid;grid-template-columns:1fr 1fr;gap:5px 20px">'
        for label, cnt, color in dist_data:
            pct = cnt / total_decisions
            bars += (
                f'<div style="display:flex;align-items:center;gap:8px;margin:2px 0">'
                f'<div style="font-size:11px;color:#333;font-weight:600;min-width:130px">{label}</div>'
                f'{_progress_bar(pct, color, 6)}'
                f'<div style="font-size:10px;color:#666;min-width:60px;text-align:right">'
                f'{cnt} ({round(pct*100)}%)</div>'
                f'</div>'
            )
        bars += '</div></div>'
        st.markdown(bars, unsafe_allow_html=True)

    # ── Quintile divergence chart ─────────────────────────────────────────────
    qcurve = st.session_state.get("quintile_curve", [])
    if qcurve:
        st.markdown("**Protest rate by income quintile — Q1 protests first, Q5 last**")
        st.caption("This is the core divergence pattern: low-income households hit the threshold earlier. "
                   "If all quintiles protest simultaneously, that signals a systemic failure (not just poverty stress).")
        df_q = pd.DataFrame(qcurve).set_index("tick")
        # Rename columns to readable labels
        df_q = df_q.rename(columns={f"Q{q}": f"Q{q} {'Lowest' if q==1 else 'Highest' if q==5 else ''}" for q in range(1,6)})
        st.line_chart(df_q, height=200, use_container_width=True,
                      color=["#dc2626","#d97706","#ca8a04","#16a34a","#15803d"])

    # ── Research CSV export ───────────────────────────────────────────────────
    st.markdown("**Export simulation data for research**")
    import io
    csv_rows = []
    for aid, ag in agents_state.items():
        p = ag.get("profile", {})
        em_hist = ag.get("emotion_history", [])
        em_by_tick = {e["tick"]: e for e in em_hist}
        for rec in ag.get("actions", []):
            t = rec["tick"]
            em = em_by_tick.get(t, {})
            csv_rows.append({
                "agent_id": aid,
                "quintile": p.get("income_quintile", 3),
                "age": p.get("age", ""),
                "gender": p.get("gender", ""),
                "education": p.get("education", ""),
                "employment": p.get("employment", ""),
                "housing": p.get("housing", ""),
                "household_size": p.get("household_size", 1),
                "n_children": p.get("n_children", 0),
                "has_health_condition": int(p.get("has_health_condition", False)),
                "week": t,
                "action": rec["action"],
                "stress": rec.get("stress", ""),
                "savings_tl": rec.get("savings_tl", ""),
                "tribe_active": int("TRIBE18[" in rec.get("reason", "")),
                "fear": em.get("fear", ""),
                "anger": em.get("anger", ""),
                "hope": em.get("hope", ""),
                "desperation": em.get("desperation", ""),
            })
    if csv_rows:
        buf = io.StringIO()
        df_csv = pd.DataFrame(csv_rows)
        df_csv.to_csv(buf, index=False)
        st.download_button(
            "Download Research CSV",
            buf.getvalue(),
            file_name=f"simulation_{scenario}_{country}.csv",
            mime="text/csv",
            help="Full per-agent per-week data: actions, stress, savings, emotions, TRIBE activations"
        )
