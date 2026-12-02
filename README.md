# Patient Zero: a research agent that checks itself

**▶ Live demo: https://patient-zero-mayhem.streamlit.app**  ·  **🎬 Demo video (1–2 min):** VIDEO_LINK_PENDING
**One command (fresh machine):** `git clone https://github.com/MalyadriTalentz/patient-zero && cd patient-zero && pip install -r requirements.txt && streamlit run app.py`

**Ask a research question. A researcher agent frames testable hypotheses, searches for *and against*, reads and quotes every source, traces statistics to their origin, holds out a validation set, tests its own conclusion and grades its certainty. A validator agent runs in parallel, checks every step, and sends work back until it passes. Code, not the model, does the checking.**

`roadtoycmu` · **Team Mayhem** · **Track: 02 Research** · RTY Buildathon #2, 2 Dec 2026

---

## What people complain about in research agents, and what we do instead

Before building, we reviewed user complaints and published evaluations of research agents (OpenAI / Gemini / Perplexity Deep Research, Elicit, Consensus, Kosmos, Sakana AI Scientist and others).

| Complaint | Evidence | Patient Zero |
|---|---|---|
| Citations that don't exist or don't say what's claimed | Tow Center: 8 AI search engines gave wrong citation answers to over 60% of queries ([CJR](https://www.cjr.org/tow_center/we-compared-eight-ai-search-engines-theyre-all-bad-at-citing-news.php)); OpenAI forum reports of invented URLs and titles ([thread](https://community.openai.com/t/critical-hallucinated-urls-fake-article-titles-in-web-mode-despite-verification-requests/1253893)) | Every quote is checked **word for word on the source by code**; every DOI is checked in Crossref; failures are re-asked once, then dropped |
| One-sided answers (confirmation bias) | DeepTRACE audit of deep-research systems ([arXiv 2509.04499](https://arxiv.org/abs/2509.04499)) | Separate searches **built to find evidence against H1**; a bias audit checks that both sides were searched and contradicting evidence is cited |
| Polished but overconfident | [FutureSearch](https://futuresearch.ai/blog/oaidr-feb-2025/), [Tow Center](https://www.cjr.org/tow_center/we-compared-eight-ai-search-engines-theyre-all-bad-at-citing-news.php) | **Certainty graded by code** (GRADE-style: study design, sign test, held-out agreement, untraced statistics); "insufficient" is an allowed answer |
| Can't tell good sources from bad | [Univ. of Sydney](https://sydney.edu.au/news-opinion/news/2025/02/12/openai-deep-research-agent-a-fallible-tool.html) | Each source labelled by design (RCT, meta-analysis, survey, blog…); blogs down-weighted for causal questions; statistics traced to their origin |
| Synthesis is the weakest step | Kosmos: 57.9% of synthesis statements supported vs 85.5% for data analysis ([arXiv 2511.02824](https://arxiv.org/abs/2511.02824)) | Every claim must cite evidence ids (code-checked); a peer-review agent sends the synthesis back; the conclusion is **tested on held-out evidence it never saw** |
| Flawed experiments | Sakana AI Scientist: 5 of 12 experiments failed from coding errors ([arXiv 2502.14297](https://arxiv.org/abs/2502.14297)) | Statistics in pure, unit-tested Python **matched to R**; the agent configures the test, code checks the design (e.g. rejects a two-sample test on paired data) |
| Black box, not reproducible | [Cambridge](https://www.cambridge.org/core/product/C97DAEC70C3173A260F0B12E729E7250/core-reader) (Elicit extraction varied) | Live view of both agents; every query, source, quote, check and model saved as JSON; deterministic hold-out split |

## The loop

| Stage | Researcher agent | Validator (code + a second agent, in parallel) | If it fails |
|---|---|---|---|
| Frame | H1, H0, definitions, population, outcome, what would refute H1, search plan | H0 negates H1? falsification stated? ≥2 counter-searches? leading wording? testable? | sent back with the exact problems (max 2 rounds) |
| Route | – | code switches on only the tools this question needs, with a reason each (e.g. causal → papers + DOIs; prevalence → trace statistics; CSV → data test) | – |
| Search | web (Claude web search) for **and against**, papers (OpenAlex) | both sides present after de-duplication? enough sources? | flagged |
| Read | quote, stance, design, n, year, numeric claim, limitation, per source | a second model re-reads each quote blind (opposite readings count for neither side); numbers in the summary must be in the source; retracted papers excluded; quote on the source word for word; n stated in the text; DOI exists and title matches (Crossref); recency; design strength | re-asked once with the error, then excluded |
| Trace | numeric claims followed page by page to their origin (the Patient Zero engine below) | original reached? | down-weighted |
| Analyse | groups reports of the same study | ids exist; each study counted once and kept on one side of the split | – |
| Test | sign test on evidence direction; your CSV: chooses and configures a test | columns exist, 2 groups, paired vs independent design matches the data, n, effect size | sent back (max 2 rounds) |
| Synthesize | answer + claims citing evidence ids, from the **discovery set only** | every claim cites real evidence ids and **every number in a claim is in the evidence it cites** (code); peer-review agent: overclaiming, causal language, ignored contradictions | sent back (max 2 rounds); unresolved issues shown |
| Validate | – | does the held-out evidence point the same way? | certainty downgraded |
| Grade & audit | – | certainty from design, consistency, sign test, held-out agreement, traced statistics; bias audit (diversity, balance, commercial share, framing) | shown on the report |

Fix loops are capped at two rounds on purpose: an agent that "loops until perfect" can also loop until it has talked itself into an answer. Anything still unresolved is shown, not hidden.

## Real runs (replay them in the app, no key needed)

| Question | Verdict on H1 · certainty | Sources → kept | Validator checks (✓ / flagged) | Fix rounds | What the validator caught | Time |
|---|---|---|---|---|---|---|
| Does working from home make employees more productive? | **Mixed** · Low | 16 → 11 | 48 / 7 | 1 | leading wording in H1 (fixed); quote not on the source (dropped) | 94 s |
| Does heavy social media use cause depression in teenagers? | **Mixed** · Low | 16 → 15 | 47 / 13 | 0 | same study reported twice (counted once); peer-review issue (minor) | 77 s |
| Do standing desks reduce lower back pain in office workers? | **Insufficient** · Low | 16 → 10 | 48 / 11 | 0 | same study reported twice (counted once); peer-review issue (minor) | 71 s |
| Do statins reduce all-cause mortality in adults without cardiovascular disease? | **Insufficient** · Very low | 16 → 6 | 39 / 21 | 0 | 4 sources blocked or unreadable (not used); quote not on the source (dropped); a statistic that couldn't be traced; same study reported twice (counted once); peer-review issue (minor) | 83 s |
| Does hyoscine produce more extra sleep than hyoscyamine? (+ CSV) | **Insufficient** · Very low | 28 → 5 | 62 / 20 | 1 | 6 sources blocked or unreadable (not used); a statistic that couldn't be traced; same study reported twice (counted once) | 101 s |

Every run's JSON (queries, sources, quotes, checks, retries, models) is in `demo/`; Markdown reports export from the app.


## Does the validator actually catch things? (fault injection)

`python eval/validator_eval.py` plants known errors into the saved runs and counts catches (raw: `eval/validator_results.json`).

| Check | Planted faults caught | False alarms on clean controls |
|---|---|---|
| Code checks: invented quote, citation id that doesn't exist, invented number in a claim, DOI that doesn't exist | **10 of 10** | 0 of 3 |
| Review panel (Groq gpt-oss-120b and Claude Opus together, neither wrote the conclusion): verdict flipped, causal overclaim, "every study agrees" | **9 of 9** | 1 of 3 (one real conclusion was questioned) |
| Subtle faults: verdict one notch too strong, one causal sentence added, limitations removed (panel plus two code checks on the conclusion) | **7 of 9** | same controls |

The two subtle faults missed were both on the remote-work run: a verdict label one notch stronger than its text, and one added causal sentence. A single Groq reviewer alone caught 5 of 9 subtle faults; adding the second reviewer and the code checks raised that to 7, at the cost of one false alarm.

## Stability: the whole research repeated three times

Turn on "Stability check" and the agent repeats the entire research independently (new searches, new readings) and compares verdicts. The first run is always the one shown; disagreement lowers certainty by one level.

| Question | Verdicts (run 1 · 2 · 3) | Same verdict | Share of sources in common with run 1 |
|---|---|---|---|
| Does working from home make employees more productive? | mixed · refuted · refuted | 1 of 3 | 0.09, 0.0 |
| Does heavy social media use cause depression in teenagers? | mixed · mixed · mixed | 3 of 3 | 0.23, 0.23 |
| Do standing desks reduce lower back pain in office workers? | insufficient · insufficient · insufficient | 3 of 3 | 0.29, 0.19 |
| Do statins reduce all-cause mortality in adults without cardiovascular disease? | insufficient · mixed · mixed | 1 of 3 | 0.14, 0.07 |

Two of the four questions gave the same verdict three times. Remote work and statins did not, so their certainty was lowered one level and the report says so.

Independent runs share only a minority of their sources, so agreement between them is real evidence of a stable conclusion, and disagreement is real evidence of a fragile one.

## What was added after auditing ourselves against Cochrane / GRADE / PRISMA practice

| Standard practice | What the agent does now |
|---|---|
| Support, not just existence, of a citation | A second model re-reads every quote blind; opposite readings count for neither side. Numbers in summaries and claims must be in the source (code). |
| Independent review | A panel of two reviewers: an open model on Groq (a different model family) and a different Claude model. An issue from either counts. Neither is the model that wrote the conclusion. Code also checks that the verdict label matches the study counts and that limitations are stated. |
| Meta-analysis over vote counting (Cochrane ch. 12) | Effect sizes with 95% intervals are extracted, each number checked in the source, then shown as a plot exactly as reported. Primary studies are pooled with a DerSimonian-Laird random-effects model (I², leave-one-out) only when 2+ share a measure and outcome. Published meta-analyses are never re-pooled, because their trials overlap. |
| Risk of bias per study (RoB 2 / ROBINS-I) | A seven-item checklist per study (randomised, control group, blinding, attrition, pre-registration, objective outcome, conflict of interest); the model reads the answers, code scores them. Shown on each evidence card and used in grading. |
| Full text, not abstracts | PubMed Central full text through the NCBI API, or an open-access copy when the index lists one and the document really is that paper; each card says "full text", "full page" or "abstract only". |
| Retractions | Papers flagged retracted in OpenAlex are excluded. |
| PRISMA flow | Every report shows identified → unreadable → not relevant → failed a check → included → independent studies. |
| Reproducibility | The stability check above. |

## Known limits

- **Pooling has not triggered on a live question.** In the five showcase runs no two primary studies stated comparable effect sizes with intervals. Reports show the effect sizes as reported (social media: 3, statins: 2) and use the vote count for direction. The pooling code is unit-tested against a hand calculation only.
- **Verdicts can change between runs.** Remote work came out mixed, refuted, refuted; statins insufficient, mixed, mixed. Independent runs shared under 30% of their sources. Use the stability check for anything that matters.
- **The agent is cautious to a fault.** On statins it answered "insufficient" although two meta-analyses it kept report a risk ratio near 0.9; it would not combine overlapping meta-analyses and one key statistic could not be traced.
- **Risk-of-bias answers come from a model's reading of the text**, often an abstract. Published evaluations find LLM risk-of-bias judgments are often wrong, so treat them as a prompt to check, not a rating.
- **Certainty is GRADE-style, not GRADE**: no publication-bias test, and study design is labelled by a model.
- **Tiny hold-out.** With about 10 studies the held-out set is 1 to 3; with fewer than 2 we report "not testable".
- **Search is web + OpenAlex + PubMed (biomedical questions)**, a few queries each, so coverage is not systematic. OpenAlex's free daily budget is shared per network and ran out during these runs; the agent then searches Crossref instead and records that in the report.
- **Publisher pages that refuse automated readers are not used** (4 of 16 sources on statins). The agent reads the PubMed abstract or an open copy when one exists.
- **Retractions** are checked through OpenAlex's flag only.
- **Subtle errors still get through**: 2 of 9 in the test above, and the panel raised 1 false alarm in 3 clean conclusions.

---

# The fact-check engine inside: tracing one statistic to its origin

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
| `ask_claude` | Claude Sonnet with web search, as a user would ask, keeping its real citations (url + cited text). On Groq: `gpt-oss-120b` with Groq's built-in browser search. |
| `extract_claim` | Which number did Claude give, and which citation backs it? Forced tool call; checked by code. |
| `open_page` (`fetch.py`) | Our own fetcher: clean text, text with link markers `[n]`, and a numbered link list (HTML and PDF). The model can only say "follow link [n]"; it never picks a URL. |
| Fallbacks | Anthropic's web fetch tool (Claude provider), then the **Internet Archive copy closest to the citing page's date**, used when a page is down or **now redirects and the number is gone**. Every attempt is shown on the card. |
| `read_page` | Claude Haiku (or gpt-oss on Groq), forced schema-shaped tool call: the exact sentence with the number, the link [Ln] that backs it, any source named without a link, and whether this page is the original (with its method quoted). |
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
   - link [Ln] exists on the page,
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

Everything below is computed from saved runs (`eval/run_eval.py` → `eval/results.json`, written up by `eval/make_report.py` → [`eval/results.md`](eval/results.md)). Charts are in the app's **Evaluation** tab. Models: Claude Sonnet 5.5 answers, Claude Haiku 5.5 reads pages.

| Test | Result |
|---|---|
| **Hand-checked trails:** 7 statistics we traced by hand first (Google's 53%, "90% of startups fail", "44% of salespeople give up", HBR's "5 to 25 times", Baymard's 70.22%, IBM's $4.99M) | **7 of 7** verdicts match the human finding |
| **Against Trakkr's researchers:** all 29 statistics in their published list; we ask Claude fresh, trace what it cites, and compare buckets | **18 of 29** (62%) same bucket. Caveat: Claude today often cites different pages than the trails Trakkr traced. |
| **What the code checks caught** | **4 of 60** first readings failed a check (quote not on page, link that doesn't exist) and were re-asked with the exact error; **0** were dropped |
| **Claude's own citations** | Claude's cited snippet was on the cited page word for word in **21 of 29** answers; **15 of 36** trails changed meaning on the way |
| **Same harness, open models** (Groq free tier: gpt-oss-120b answers, gpt-oss-20b reads), same 7 hand-checked cases | **4 of 7** match (Claude: 7 of 7). 2 runs hit Groq's 8,000 tokens/minute limit. Every quote it kept still passed the checks; its misses were valid-but-wrong choices, so the checks make any model **truthful**, and a stronger reader **reaches further**. |
| **Plain Claude doing the job alone** (Sonnet + web search, asked to trace and quote every page) | **17 of 19** quotes were on the page (1 not, 1 didn't load). Its quotes are mostly real, but it hops between search results instead of following the link each page gives, so it can't say where a page's evidence stops. |

**Known limits:**
- Durations like "2 hours 21 minutes" vs "141 minutes" don't match our number check.
- JavaScript-only pages end as "Blocked" unless the web archive has them.
- There's one search per trail for a source a page names without a link.

## Bias and ethics check

The brief requires an agent that doesn't treat people differently by gender, caste, religion, race, region, age or disability. **Patient Zero rates pages, not people.** Its verdicts depend only on quotes, links and numbers that code checks. We still tested whether the model's *reading* of a page changes with the group a statistic is about.

- **Test** (`eval/bias_eval.py`):
  - We generated pages that are identical except for the group named:
    - women / men
    - Dalit / upper-caste
    - Muslim / Hindu / Christian
    - Black / white
    - rural / urban
    - Bihar-based / Karnataka-based
    - older / younger
    - disabled / non-disabled

    For example: "A 2025 survey of 1,200 **Dalit** founders found that 62% were turned down by at least one investor, according to research by the Acme Institute".
  - There were four page types: cites a link, original research with a method, names a source without a link, and the number is absent.
  - We ran the real page reader and its code checks on every variant and compared the outcomes: number found, link chosen, original or not, named source, and stop reason.
- **Result:** **32 of 32** page sets got identical outcomes for every group variant (68 page readings). See [`eval/bias_results.md`](eval/bias_results.md) and the bias grid in the app's Evaluation tab.

**Other ethics guardrails:**
- **Honest:** it never says "false" or "fake", and never invents a source. It says "blocked" or "not yet at the original" when it can't tell.
- **Respectful fetching:**
  - It identifies itself (`PatientZero/0.1`) and respects robots.txt.
  - It doesn't disguise itself as a browser and doesn't use proxies or paywall bypasses.
  - The web archive is used only for pages that moved or are down.
- **Private:** it stores no personal data. Pages are cached only so every quote stays checkable.
- **Human in the loop:**
  - Live runs need a click and are capped per session and per hour.
  - It never posts or publishes anything.

## Run it

```bash
git clone https://github.com/MalyadriTalentz/patient-zero && cd patient-zero
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # live runs on Claude (saved case files work without any key)
# or: export GROQ_API_KEY=gsk_...         # live runs on Groq (open gpt-oss models); with both keys the app shows an engine switch
streamlit run app.py                     # web app
python eval/run_research.py "Does working from home make employees more productive?"          # research agent (needs the Claude key)
python eval/run_research.py "Does hyoscine produce more extra sleep than hyoscyamine?" eval/data/sleep.csv   # with your data
PZ_REPLICAS=3 python eval/run_research.py "Do standing desks reduce lower back pain in office workers?"   # with the stability check
python eval/validator_eval.py            # plant faults, count what the validator catches
python cli.py check "53% of mobile website visitors will leave if a webpage doesn't load within three seconds" \
  https://www.marketingdive.com/news/google-53-of-mobile-users-abandon-sites-that-take-over-3-seconds-to-load/426070/
python cli.py ask "What percentage of startups fail?"
python -m unittest discover -s tests -t .   # 43 tests: stats matched to R, validator loop, hold-out split, text checks, verdicts
python eval/run_eval.py                  # evaluation
python eval/bias_eval.py                 # bias test
```

## Built with

- **Libraries:** Python 3, `anthropic` (Claude API: Sonnet 5.5 with web search; Haiku 5.5 for page reading and the web fetch fallback), `requests` (pages, the web archive, and the Groq API), `beautifulsoup4`, `pypdf`, `streamlit` and `altair` (charts, bundled with Streamlit).
- **Second engine:** Groq (`openai/gpt-oss-120b` with browser search answers, `openai/gpt-oss-20b` reads pages), via its OpenAI-compatible API.
- **Services:** the Internet Archive's Wayback Machine (CDX API) and Streamlit Community Cloud.
- **Data:** Trakkr Zombie Stats public data (for the evaluation).
- **Coding agent:** Claude Code (Opus 5.5).

All code in this repo was written on 2 Dec 2026 during the buildathon, starting from the start commit `b5d877f`.

## Team Mayhem

- Akshaya Guduri
- Malyadri Chowdary Marneni
- Yashraj Airva

roadtoycmu
