# Patient Zero

**▶ Live demo: https://patient-zero-mayhem.streamlit.app**  ·  **🎬 Demo video (1–2 min):** VIDEO_LINK_PENDING
**One command (fresh machine):** `git clone https://github.com/MalyadriTalentz/patient-zero && cd patient-zero && pip install -r requirements.txt && streamlit run app.py`

**Patient Zero takes a statistic an AI gives you, follows the pages it cites back toward the source, and shows exactly where the evidence stops. Code checks every step.**

> "Your AI cites the last page that repeated a number. Patient Zero finds where it came from."

`roadtoycmu` · **Team Mayhem** · **Track: 02 Research** · RTY Buildathon #2, 2 Dec 2026

---

## The problem

Ask any AI assistant for a statistic and you get a confident number with a link. That link is usually **the last page that repeated the number**, not the research that produced it.

- **Trakkr's Zombie Stats study** (Oct 2026, [report](https://trakkr.ai/trakkr-research/zombie-stats), [data](https://trakkr.ai/data/zombie-stats.json)) traced **1,285 statistics** cited by 5 AI assistants:
  - **40%** led to a study saying the same thing,
  - **8%** to a study that said something **different**,
  - **40%** stopped at a source nobody could check,
  - **11%** led nowhere.

  Only **21%** of the pages AIs cited were original research, and **54%** were company blogs. The cited page didn't even contain the number **18.5%** of the time.
- **Their AI judge alone found 23% sourced; human checking corrected that to 40%.** Models miss originals and over-trust repeaters, so a model's opinion is not a verdict.
- **Others find the same:** Stanford's SourceCheckup found about **30%** of GPT-4o-with-search statements unsupported by the sources they cited. A 2025 meta-analysis (PMC12285159) found **16.9%** of quotations in medical papers incorrect, with no improvement over time.

**Who has this problem:** students, researchers, journalists, analysts and founders, anyone who pastes an AI-sourced number into a report, deck or paper. Checking one number by hand means opening four or five pages, finding the sentence, finding which link backs it, noticing a page that now redirects, and spotting that "visits" quietly became "visitors". It takes about 20 minutes, so nobody does it.

**A real example:**
- Marketing Dive (2016) says **"53% of mobile website visitors will leave"** if a page takes over 3 seconds, and links to "research by Google".
- That link now **redirects to a generic page without the number**.
- The 2016 archive copy says **"53% of mobile site visits are abandoned"**, and Google's own post says **"53% of visits are *likely* to be abandoned"** (n=3.7K sites, March 2016).

*Visits* became *visitors*, and *likely* became *will*. Patient Zero finds this on its own.

## Why it needs an agent, and why the agent needs a harness

Every page is different. Deciding *which* link or footnote backs a number, whether a page is the original research, and whether "visits" and "visitors" mean the same thing all need a model. **Trusting** that reading needs a harness, because a model will happily quote a sentence that isn't on the page or point at a link that doesn't exist. So in Patient Zero the model only **reads**; code **checks** everything it says, and code decides the **verdict**.

## How the harness works

```
Claude + web search ─► answer + real citation ─► open_page ─► read_page (model) ─► CODE CHECKS ─► follow link [n] ─┐
                                                     ▲                                                              │
                                                     └──────────────────────────── loop ◄───────────────────────────┘
stop: original research with its method quoted · no source · names a source without a link · number not on page
      · blocked · loop · 5 pages / time budget            verdict = pure function of the checked steps
```

**Tools** (`patientzero/`)

| Tool | What it does |
|---|---|
| `ask_claude` | Claude Sonnet with web search, as a user would ask. Keeps its real citations (url + cited text). |
| `extract_claim` | Which number did Claude give, and which citation backs it? Forced tool call; checked by code. |
| `open_page` (`fetch.py`) | Our own fetcher: clean text, text with link markers `[n]`, and a numbered link list (HTML and PDF). The model can only say "follow link [n]"; it never picks a URL. |
| Fallbacks | Anthropic's web fetch tool, then the **Internet Archive copy closest to the citing page's date**, used when a page is down or **now redirects and the number is gone**. Every attempt is shown on the card. |
| `read_page` | Claude Haiku, forced schema-shaped tool call: the exact sentence with the number, the link [n] that backs it, any source named without a link, and whether this page is the original (with its method quoted). |
| `compare` | What changed between a source and the page repeating it: number, measure, population, year, place, certainty. |
| `find_named_source` | When a page says "according to Google" with no link: one search, and the page found must state the number. |

**Memory**
- Every fetched page is saved with its fetch time and route (`cache/`), so every quote stays checkable and replayable.
- Every trail is saved as JSON (`runs/`), including every check, retry and failed fetch. The hosted demo replays saved trails instantly (`demo/`).

**Loop and stop rules** (`trace.py`)
- Open, read, check, follow the cited link, and repeat.
- Stop at:
  - original research with its method quoted,
  - no source given,
  - a source named without a link (after one search),
  - the number not on the page,
  - blocked,
  - a loop,
  - 5 pages or the time budget. That last case says "not yet at the original" and names the next source.

**Guardrails**
1. **Code checks every claim the model makes:**
   - the quote is on the page word for word,
   - the number in the quote matches (digits, words like "five", ratios like "one in four"),
   - link [n] exists on the page,
   - the method quote is on the page.

   A failed check goes back to the model **once with the exact error**. If it fails again, that part is dropped, never used.
2. **Verdicts are decided by code**, as a pure, unit-tested function of the checked steps. They state facts ("no source given on page 2", "names Google but gives no link") and **never say "false"**.
3. **Honest fetching:**
   - Patient Zero uses an honest user agent (`PatientZero/0.1`) and respects robots.txt.
   - It never disguises itself as a browser and never uses proxies or paywall bypasses.
   - If Python's HTTP client is refused, it retries once with curl, using the **same** user agent.
   - A refusal is reported as "Blocked".
4. **Cost guard on the public demo:**
   - saved trails by default,
   - a click before any live run,
   - 3 live runs per session,
   - an hourly cap.

Full detail: [docs/how-it-works.md](docs/how-it-works.md).

## Evaluation

EVAL_PENDING

## Bias and ethics check

BIAS_PENDING

## Run it

```bash
git clone https://github.com/MalyadriTalentz/patient-zero && cd patient-zero
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # only needed for live runs; saved trails work without it
streamlit run app.py                     # web app
python cli.py check "53% of mobile website visitors will leave if a webpage doesn't load within three seconds" \
  https://www.marketingdive.com/news/google-53-of-mobile-users-abandon-sites-that-take-over-3-seconds-to-load/426070/
python cli.py ask "What percentage of startups fail?"
python -m unittest discover -s tests -t .   # tests: text checks, loop and stop rules, verdicts
python eval/run_eval.py                  # evaluation
python eval/bias_eval.py                 # bias test
```

## Built with

- **Libraries:** Python 3, `anthropic` (Claude API: Sonnet 5.5 with web search; Haiku 5.5 for page reading and the web fetch fallback), `requests`, `beautifulsoup4`, `pypdf` and `streamlit`.
- **Services:** the Internet Archive's Wayback Machine (CDX API) and Streamlit Community Cloud.
- **Data:** Trakkr Zombie Stats public data (for the evaluation).
- **Coding agent:** Claude Code (Opus 5.5).

All code in this repo was written on 2 Dec 2026 during the buildathon, starting from the start commit `b5d877f`.

## Team Mayhem

- Akshaya Guduri
- Malyadri Chowdary Marneni
- Yashraj Airva

roadtoycmu
