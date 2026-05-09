# Family Life Simulator — Design Specification

**Date:** 2026-04-03
**Author:** Ege + Claude
**Status:** Approved (brainstorming complete)

---

## 1. Purpose

Build a 3D real-time family life simulator where AI-powered agents live, think, interact, and respond to crisis events. Each family member has a 6-layer cognitive architecture that produces genuinely human-like behavior — no prompt engineering, the science is encoded in the system architecture.

**Target demo:** 2 weeks from now. Show a 4-person Turkish family living through an economic crisis. Agents talk to each other, make real decisions with visible reasoning, and react to injected events.

**What this is NOT:** A dashboard, a chart, or a statistical sampling tool. This is a living world you watch like a TV show — with real AI reasoning under the hood.

---

## 2. System Architecture

```
KULLANICI
  │ (izle, profil düzenle, olay enjekte et)
  │ WebSocket (real-time, bidirectional)
  ▼
FRONTEND (React + React Three Fiber + Zustand)
  ├── 3D Scene: low-poly house, animated characters, speech bubbles
  └── UI Panels: agent cards, emotion bars, thought stream, event injector
  │
  │ WebSocket
  ▼
BACKEND (FastAPI + Python async)
  ├── Simulation Engine: tick-based (1 tick = 1 simulated hour)
  ├── Agent System: 4 agents, each with 6-layer cognitive architecture
  ├── World State: rooms, economy, food stock, external events
  └── LLM Integration: Claude API (Opus for complex, Haiku for routine)
```

### Time System
- 1 simulated day = 24 ticks
- 1x speed: 1 tick ≈ 2.5 min real time → 1 day ≈ 1 hour
- 2x speed: 1 tick ≈ 1.25 min → 1 day ≈ 30 min
- 4x speed: 1 tick ≈ 37 sec → 1 day ≈ 15 min
- Pause: freeze simulation, inspect agent states

---

## 3. Agent Cognitive Architecture (6 Layers)

Each of the 4 family members runs this identical architecture with different parameters.

### Layer 1: Drives (Python, no LLM, every tick)

Maslow-inspired needs system. Each drive: 0.0 (satisfied) → 1.0 (critical).

| Drive | Decay rate | Reset trigger |
|-------|-----------|---------------|
| `hunger` | +0.04/tick | Eating → 0.0 |
| `fatigue` | +0.06/tick | Sleeping → 0.0 |
| `financial_anxiety` | f(income, expenses, savings) | Positive cash flow → decrease |
| `social_need` | +0.02/tick | Conversation → decrease |
| `safety` | f(external threats) | Threat removal → decrease |
| `comfort` | f(home environment) | Clean/warm home → low |

**Critical rule:** Drive > 0.8 → emergency mode → System 1 auto-response (no LLM call).

### Layer 2: Emotions (TRIBE-inspired computation)

Based on PAD model (Pleasure-Arousal-Dominance) + specific emotions:

| Emotion | Triggers | Behavioral effect |
|---------|----------|-------------------|
| `happiness` | Needs met, positive events | Social, helpful |
| `anxiety` | Financial threat, uncertainty | Savings mode, avoidance |
| `anger` | Injustice, blocked needs | Argument, protest |
| `sadness` | Loss, broken hope | Withdrawal, more sleep |
| `hope` | Positive news, solutions visible | Proactive, planning |

**Emotion math:**
- Event → emotion delta (event-specific mapping, TRIBE v2 style)
- Per-tick decay: emotion *= 0.95 (normal), *= 0.99 (trauma — slow decay)
- Emotions passed to LLM as structured data, not prompt text
- Emotional filter on perception: high anxiety amplifies negative signals

### Layer 3: Memory (Structured JSON + retrieval)

Three memory types:

**Working memory** (always in LLM context):
- Last 3-4 ticks of events
- Current location, current action
- Recent conversations

**Episodic memory** (JSON store, scored):
```json
{
  "timestamp": "day3_tick14",
  "event": "Argued with wife about money. She wants savings, I mentioned school fees.",
  "importance": 0.8,
  "emotions_felt": {"anger": 0.4, "anxiety": 0.6},
  "people_involved": ["wife"]
}
```

**Semantic memory** (persistent facts):
- Learned patterns: "Wife bargains at market"
- Routines: "Grandmother sleeps at 9pm"
- Ongoing context: "Son stressed about math exam"

**Retrieval scoring:**
```
score = 0.5 * recency + 0.3 * importance + 0.2 * relevance_to_situation
```
Top 5 memories retrieved per decision.

### Layer 4: Perception (automatic, every tick)

What the agent "sees":
- **Home:** Who is where, what they're doing, food availability, home cleanliness
- **Other agents:** "Wife looks sad", "Son locked himself in room"
- **Economy:** Monthly bills, remaining money, market prices
- **External:** News (crisis, inflation), gossip from neighbors

Emotional perception filter:
```python
if anxiety > 0.5:
    amplify("financial_threats", factor=1.5)
    dampen("positive_news", factor=0.7)
```

### Layer 5: Reasoning — Dual Process

**System 1 (automatic, no LLM, instant, free):**
- hunger > 0.8 → go to kitchen, eat
- fatigue > 0.85 → go to bed, sleep
- Routine hours → follow daily schedule
- Habit patterns (Wood & Neal): repeated actions become automatic

**System 2 (LLM call, deliberate, for important moments):**

Triggers for System 2:
- Novel/unexpected event ("Got fired")
- Conflicting drives ("Hungry but no money for food")
- Social interaction needed ("Need to talk to wife about finances")
- Important decision ("Should we emigrate?")

LLM context assembly (NOT prompt engineering — structured data):
```json
{
  "identity": {"name": "Mehmet", "age": 38, "personality_ocean": {...}},
  "drives": {"hunger": 0.3, "financial_anxiety": 0.72, "social_need": 0.5},
  "emotions": {"anxiety": 0.72, "anger": 0.35, "hope": 0.15},
  "working_memory": ["Got fired today", "Haven't told wife yet"],
  "retrieved_memories": ["Last time we had money problems, wife cried for days"],
  "perception": {"wife_in_kitchen_cooking": true, "son_in_room_studying": true},
  "relationships": {"wife": {"trust": 0.8, "recent_tension": 0.4}}
}
```

System prompt is minimal: "You are a human. Share your thoughts and decide what to do."
All complexity is in the DATA, not the prompt.

**LLM response format:**
```json
{
  "thought": "I need to tell Ayşe about losing my job, but she's cooking... maybe after dinner.",
  "action": "sit_in_living_room",
  "speech": null,
  "emotion_shift": {"anxiety": +0.1, "hope": -0.05}
}
```

**Model selection:**
- Complex decisions & important conversations: Claude Opus 4.6
- Routine conversations & minor decisions: Claude Haiku 4.5

### Layer 6: Actions

| Category | Actions |
|----------|---------|
| Physical | go_to_room, eat, drink, sleep, clean, sit, stand |
| Social | talk_to(person, topic), argue, comfort, hug, ask_for_help |
| Economic | grocery_shop, pay_bill, save_money, spend, borrow |
| Personal | watch_tv, use_phone, pray, read, exercise |
| Crisis | check_bank, update_cv, ask_neighbor_loan, look_for_job |

Each action:
- Updates world state (savings, food stock, room positions)
- Affects other agents' perception ("Dad is sitting alone in the dark")
- May trigger other agents' System 2 ("Dad looks upset, should I ask?")

### Relationship Model

Each agent-pair has a relationship state:

| Dimension | Range | Description |
|-----------|-------|-------------|
| `trust` | 0.0-1.0 | How much they trust this person |
| `closeness` | 0.0-1.0 | Emotional bond strength |
| `tension` | 0.0-1.0 | Current conflict level |
| `dependency` | 0.0-1.0 | How much they rely on this person |

**Initial values (default family):**

| Pair | Trust | Closeness | Tension | Dependency |
|------|-------|-----------|---------|------------|
| Mehmet ↔ Ayşe (spouses) | 0.80 | 0.75 | 0.15 | 0.60 |
| Mehmet ↔ Cem (father-son) | 0.70 | 0.55 | 0.20 | 0.10 |
| Mehmet ↔ Hatice (son-mother) | 0.85 | 0.70 | 0.10 | 0.15 |
| Ayşe ↔ Cem (mother-son) | 0.80 | 0.80 | 0.10 | 0.15 |
| Ayşe ↔ Hatice (daughter-in-law) | 0.60 | 0.50 | 0.25 | 0.10 |
| Cem ↔ Hatice (grandson-grandmother) | 0.75 | 0.65 | 0.05 | 0.20 |

**Update rules:**
- Positive conversation → trust += 0.03, tension -= 0.05
- Argument → tension += 0.15, trust -= 0.05
- Helping in crisis → closeness += 0.08, trust += 0.05
- Betrayal/broken promise → trust -= 0.20, tension += 0.20
- Time without interaction → closeness -= 0.01/day

---

## 4. Agent-to-Agent Conversation

When Agent A decides to talk to Agent B:

1. A's System 2 generates speech (LLM call with A's full context)
2. Speech delivered to B as perception event
3. B's System 2 triggers (conversation is always System 2)
4. B generates response (LLM call with B's full context + A's speech)
5. Exchange continues until one agent decides to stop (LLM outputs `"end_conversation": true`)
6. Both agents store conversation in episodic memory

Max conversation turns: 6-8 (to prevent runaway cost)

Conversation displayed:
- 3D: speech bubbles above characters
- UI: scrolling chat log in side panel

---

## 5. 3D Frontend

### Tech Stack
- React 19 + TypeScript
- React Three Fiber (R3F) + @react-three/drei
- Zustand (state management)
- WebSocket (native browser API)

### House Scene
- 5-room apartment: bedroom, bathroom, kid's room, living room, kitchen
- Low-poly stylized aesthetic (Kenney Furniture Kit, warm colors)
- Cutaway walls: automatic transparency based on camera angle
- Warm ambient + per-room point lights
- Color palette: cream walls (#f5f0e8), wood floor (#d4a574), warm accents

### Characters
- Low-poly humanoid models (Quaternius or Kay Lousberg, CC0)
- Mixamo animations: idle, walk, sit, talk, sleep, eat, cook, phone
- Crossfade transitions between animations
- Each family member: distinct clothing color for identification
- Room graph pathfinding (BFS through doorway waypoints, no navmesh needed)

### Camera
- Default: high-angle perspective (Sims 4 style), OrbitControls
- Follow mode: click character → camera tracks them
- Zoom: scroll wheel

### UI Panels (right side)
- Time display + speed controls (1x / 2x / 4x / pause)
- Agent cards: name, age, dominant emotion bar, current action, last thought
- Conversation stream: real-time agent-to-agent dialogue log
- Event injector: dropdown of preset events + custom text input
- Profile editor: click agent → modal with editable parameters

### Speech/Thought Bubbles
- CSS2DRenderer (HTML overlay in 3D space)
- Speech: white bubble, normal text
- Thought: grey bubble, italic, 💭 prefix
- Auto-fade after 5 seconds

---

## 6. Starting Configuration

### Default Family
| Member | Name | Age | Role | Income | Personality (OCEAN dominant) |
|--------|------|-----|------|--------|------------------------------|
| Father | Mehmet | 38 | Formal employee | 22,000 TL/mo | High conscientiousness, moderate neuroticism |
| Mother | Ayşe | 35 | Formal employee | 18,000 TL/mo | High agreeableness, moderate openness |
| Son | Cem | 16 | Student | 0 (dependent) | High openness, high neuroticism |
| Grandmother | Hatice | 65 | Retired | 8,000 TL/mo pension | High agreeableness, low openness |

All parameters editable via profile editor.

### Preset Crisis Scenarios
1. **Economic crisis** — Inflation ramps from 1x to 2.5x over 7 days, father gets fired day 3
2. **Health crisis** — Grandmother diagnosed with cancer day 2, treatment costs
3. **Political unrest** — Protests in the neighborhood, curfew, supply disruption
4. **Natural disaster** — Earthquake day 1, home damage, displacement
5. **Custom** — User writes free-text event at any time

---

## 7. Cost Estimate

Per simulated day (24 ticks):
- System 1 automatic decisions: $0.00 (no LLM)
- System 2 decisions (~10 per agent per day): 4 agents × 10 = 40 Opus calls ≈ $0.60
- Routine conversations: ~20 Haiku calls ≈ $0.02
- **Total: ~$0.62 per simulated day**
- **Demo (3-5 days): < $3.00**
- **Crisis days may hit 2-3x normal (~$1.50/day). Full 5-day crisis demo budget: ~$5-8**

### Resilience
- On Claude API timeout/error: agent falls back to System 1 for that tick
- Retry with exponential backoff (1s, 2s, 4s, max 3 attempts)
- Conversation interrupted mid-turn: store partial memory, resume next tick
- If API is fully down: all agents run System 1 only (simulation continues, just less "thinking")

### Deployment
- Demo runs on **localhost** (FastAPI backend + React dev server)
- No cloud deployment needed for the initial demo
- Future: Vercel (frontend) + Railway (backend) if remote demo needed

---

## 8. What We Reuse From Existing Code

From `Simulation Test/human-sim/`:
- `agents.py`: Profile generation logic (OCEAN, loss aversion, household composition)
- `tribe_emotions.py`: Emotion delta computation (event → brain regions → emotions)
- `behavioral_model.py`: WVS behavioral parameters, action probability foundations
- `config.py`: Income quintiles, demographic distributions, spending ground truth
- `tribe_v2_encoder.py`: Text → 18 brain region activations (for emotion grounding)

These are adapted into the new architecture, not used as-is.

---

## 9. Parallel 2-Week Timeline

| Day | Track A: Agent System + Backend | Track B: 3D Frontend |
|-----|-------------------------------|---------------------|
| 1 | Project scaffold, FastAPI, Agent class, World state | R3F setup, house scene, furniture, lighting |
| 2 | Layer 1-2: Drives + Emotions | Character models + animation system |
| 3 | Layer 3-4: Memory + Perception | Room graph pathfinding, cutaway walls |
| 4 | Layer 5: Dual-process (System 1 + Claude API) | WebSocket client, state consumer |
| 5 | **FIRST INTEGRATION** — backend → WS → 3D characters move with real AI decisions |
| 6 | Agent-to-agent conversation engine | Speech bubbles + thought display |
| 7 | Event injection system + preset scenarios | UI panels (agent cards, emotion bars) |
| 8 | Conversation quality tuning, memory fine-tuning | Profile editor + event injector UI |
| 9 | Scenario system (preset crisis scenarios) | Time controls (1x/2x/4x/pause) |
| 10 | Backend stress test, cost optimization | Visual polish (shadows, animation timing) |
| 11-12 | **FULL INTEGRATION** — bug fix, consistency fixes, edge cases |
| 13-14 | **DEMO PREP** — test 2-3 scenarios, final polish, deployment |

**Day 5 milestone:** First time seeing 3D characters move with real AI reasoning. Critical motivational checkpoint.

---

## 10. Verification Plan

1. **Agent brain unit test:** Run 1 agent for 24 ticks, verify drives decay/reset correctly, emotions respond to events, memories are stored and retrieved
2. **Conversation test:** Two agents have a 6-turn conversation about a stressful event, verify coherent dialogue
3. **3D rendering test:** All 4 characters animate correctly (walk, sit, talk, sleep), speech bubbles display
4. **Integration test:** Full 3-day simulation, verify 3D world reflects backend state accurately
5. **Demo scenario test:** Run "economic crisis" preset, verify family responds realistically (father anxious → tells wife → wife adjusts spending → son notices tension)
6. **Cost test:** Measure actual API cost for 1 simulated day, verify < $1.00
