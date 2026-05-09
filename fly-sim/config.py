"""
Configuration for the fly simulation experiment.
"""

import os

# --- API ---
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "deepseek/deepseek-chat-v3-0324"

# --- Cost / token controls ---
MAX_OUTPUT_TOKENS = 100       # per agent per tick
MAX_TICKS = 15                # per simulation run
NUM_CONSTRAINED = 5
NUM_FREE = 5
NUM_BEHAVIORAL = 5
BUDGET_USD = 10.0             # hard stop

# DeepSeek Chat v3 via OpenRouter
# Input: ~$0.27 / 1M tokens  |  Output: ~$1.10 / 1M tokens
COST_PER_INPUT_TOKEN  = 0.27  / 1_000_000
COST_PER_OUTPUT_TOKEN = 1.10  / 1_000_000

# --- Simulation ---
GRID_WIDTH  = 20
GRID_HEIGHT = 20
RANDOM_SEED = 42
