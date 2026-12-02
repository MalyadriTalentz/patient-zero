"""Settings. Override any of them with environment variables."""
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"   # every fetched page, saved with its fetch time (memory for replays and evals)
RUNS = ROOT / "runs"     # every trail as JSON
DEMO = ROOT / "demo"     # committed trails for the hosted demo

ASK_MODEL = os.getenv("PZ_ASK_MODEL", "claude-sonnet-5-5")    # step 0 (web search) and named-source search
READ_MODEL = os.getenv("PZ_READ_MODEL", "claude-haiku-5-5")   # per-page reading, change comparison, claim extraction

# Honest identity. Never a browser user agent, never a service that gets around a site's refusal.
USER_AGENT = os.getenv("PZ_USER_AGENT", "PatientZero/0.1 (research prototype; traces cited statistics)")
FETCH_TIMEOUT = float(os.getenv("PZ_FETCH_TIMEOUT", "25"))
MAX_PAGES = int(os.getenv("PZ_MAX_PAGES", "5"))
TIME_BUDGET = float(os.getenv("PZ_TIME_BUDGET", "150"))       # seconds per trail
READ_RETRIES = int(os.getenv("PZ_READ_RETRIES", "1"))         # retries after a failed check, with the exact error
MAX_SEARCHES = int(os.getenv("PZ_MAX_SEARCHES", "1"))         # searches for a named-but-unlinked source per trail


def api_key() -> str | None:
    """ANTHROPIC_API_KEY from the environment, Streamlit secrets, or a gitignored .key file."""
    k = os.getenv("ANTHROPIC_API_KEY")
    if k:
        return k.strip()
    try:
        import streamlit as st
        k = st.secrets.get("ANTHROPIC_API_KEY")  # hosted demo
        if k:
            return str(k).strip()
    except Exception:
        pass
    f = ROOT / ".key"
    return f.read_text().strip() if f.exists() else None
