"""Configuration of the agentic layer (models, limits, paths).

The classic RAG configuration (chunking, embeddings, Top-k, threshold...) is
reused unchanged from src/config.py. Every value can be overridden in .env.
"""

from __future__ import annotations

import os

from src import config as rag_config

PROJECT_ROOT = rag_config.PROJECT_ROOT
DB_PATH = PROJECT_ROOT / "data" / "crypto.db"
RESULTS_DIR = PROJECT_ROOT / "results"
CHECKPOINT_DB = PROJECT_ROOT / "data" / "memory.sqlite"

GROQ_API_KEY = rag_config.GROQ_API_KEY

# --------------------------------------------------------------------------- #
# Model routing. The Groq free tier gives each model its own quota
# (100 requests / day, 8k tokens / min), so the roles are spread over models.
# --------------------------------------------------------------------------- #
ORCHESTRATOR_MODEL = os.getenv("ORCHESTRATOR_MODEL", "qwen/qwen3.8-27b")   # fast structured planning
SYNTHESIZER_MODEL = os.getenv("SYNTHESIZER_MODEL", "openai/gpt-oss-120b")
AGENT_MODEL = os.getenv("AGENT_MODEL", "openai/gpt-oss-20b")          # Doc / SQL / Web / Analyst
CRITIC_MODEL = os.getenv("CRITIC_MODEL", "qwen/qwen3.8-27b")          # Reflection
GUARD_MODEL = os.getenv("GUARD_MODEL", "meta-llama/llama-prompt-guard-2-86m")
USE_PROMPT_GUARD_MODEL = os.getenv("USE_PROMPT_GUARD_MODEL", "true").lower() == "true"

TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", rag_config.LLM_TEMPERATURE))

# Rate limits: how long a call may wait for the quota to come back (seconds).
# The UI keeps this short; the evaluation scripts raise it to run unattended.
MAX_RATE_LIMIT_WAIT_S = float(os.getenv("MAX_RATE_LIMIT_WAIT_S", 90))

# --------------------------------------------------------------------------- #
# Iteration limits and guardrails
# --------------------------------------------------------------------------- #
MAX_REPLANS = int(os.getenv("MAX_REPLANS", 1))          # orchestrator re-planning after Reflection
MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", 1))      # synthesizer rewrites after Reflection
AGENT_RECURSION_LIMIT = int(os.getenv("AGENT_RECURSION_LIMIT", 11))  # ~5 tool calls per agent
GRAPH_RECURSION_LIMIT = int(os.getenv("GRAPH_RECURSION_LIMIT", 40))
MAX_TASKS_PER_PLAN = 5
MAX_QUESTION_CHARS = 1500
HISTORY_MESSAGES = 6                                    # turns shown to the orchestrator

# SQL tool
SQL_MAX_ROWS = 30
SQL_TIMEOUT_S = 5.0

# Web tool
WEB_MAX_RESULTS = 5
WEB_PAGE_MAX_CHARS = 2500
WEB_TIMEOUT_S = 15

AGENTS = ("doc_agent", "sql_agent", "web_agent", "analyst_agent")

# Fault injection for the functional error tests (comma list: web, sql, synthesizer).
# Read at call time, so tests can set config.FAULTS directly.
FAULTS = {f.strip() for f in os.getenv("CRYPTORAG_FAULTS", "").split(",") if f.strip()}
