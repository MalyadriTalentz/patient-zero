"""Research agent. A researcher runs the research process; a separate validator agent checks every stage in parallel
and sends fixes back until the stage passes (or the fix budget runs out, which is flagged in the report).

Stages: frame (hypotheses, definitions, falsification, search plan) -> route tools -> search for AND against ->
read every source and quote it (checked by code) -> trace numeric claims to their origin (Patient Zero) ->
hold out a validation set -> test the hypothesis (sign test; user data if given) -> synthesize from the discovery set
-> test the conclusion on the held-out set -> peer review -> grade certainty -> audit bias -> report.
"""
from __future__ import annotations

import contextvars
import csv
import datetime as dt
import hashlib
import io
import json
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from . import config, fetch, llm, scholar, stats, trace
from .textcheck import figure_in_text, first_figure, numbers_in, quote_on_page

FIX_ROUNDS = 2
MIN_USABLE = 5     # fewer usable sources than this triggers one more search round
READ_BUDGET = 110   # seconds for the whole reading stage
STUDY_RANK = {"meta-analysis or systematic review": 5, "randomised experiment": 4, "observational study": 3,
              "survey": 2, "qualitative study": 2, "modelling or simulation": 2, "official statistics": 3,
              "expert opinion, news or blog": 1, "other": 1}
TOOLS = [
    ("frame", "Frame hypotheses", "Turn the question into H1/H0, definitions and what would refute it"),
    ("web_search", "Web search", "Find sources on the open web"),
    ("scholar", "Scholarly search", "Find peer-reviewed papers (OpenAlex): DOIs, years, citation counts"),
    ("pubmed", "PubMed + PMC full text", "Biomedical literature via NCBI's API: indexed study designs, retraction flags, open full text"),
    ("counter", "Counter-evidence search", "Search for evidence AGAINST the hypothesis (anti-confirmation bias)"),
    ("read", "Read, quote, re-read blind", "Every quote checked on the page by code; stance re-read blind by a second model"),
    ("trace", "Trace statistics", "Follow numeric claims back to their origin (Patient Zero)"),
    ("doi", "Verify citations", "Every DOI exists and matches its title (Crossref); retracted papers excluded"),
    ("holdout", "Hold-out validation set", "Keep some evidence unseen, then test the conclusion on it"),
    ("signtest", "Meta-analysis + vote count", "Pools effect sizes that share a measure and outcome (random effects, I², leave-one-out); vote count otherwise"),
    ("data", "Analyse your data", "Configure and run a statistical test on an uploaded CSV"),
    ("review", "Independent peer review", "Two reviewers that did not write it: an open model on Groq and a different Claude model"),
    ("grade", "Grade certainty", "GRADE-style certainty from study designs, consistency and validation"),
    ("bias", "Bias audit + risk of bias", "Per-study risk-of-bias checklist; source diversity, balance, commercial sources, framing"),
]


# ------------------------------------------------------------------ run state, shared by the two agents

class Run:
    def __init__(self, question: str, has_data: bool):
        self.lock = threading.Lock()
        self.texts = {}   # source text kept in memory for follow-up passes; not saved with the run
        self.d = {"id": dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], "question": question,
                  "started": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
                  "models": {"lead": config.ASK_MODEL, "reader": config.READ_MODEL, "blind_reader": config.ASK_MODEL, "reviewer": None},
                  "has_data": has_data, "tools": [], "stages": [], "validator": [], "sources": [], "evidence": [],
                  "frame": None, "analysis": {}, "data_test": None, "synthesis": None, "grade": None, "bias": [],
                  "report": None, "log": [], "done": False}

    def stage(self, key, title, status="running", detail=""):
        with self.lock:
            for s in self.d["stages"]:
                if s["key"] == key:
                    s.update(status=status, detail=detail or s["detail"], t=round(time.time() - self.t0, 1))
                    return
            self.d["stages"].append({"key": key, "title": title, "status": status, "detail": detail, "rounds": 0,
                                     "t": round(time.time() - self.t0, 1)})

    def bump(self, key):
        with self.lock:
            for s in self.d["stages"]:
                if s["key"] == key:
                    s["rounds"] += 1

    def check(self, stage, name, ok, detail="", severity="major", fix=""):
        with self.lock:
            self.d["validator"].append({"stage": stage, "check": name, "ok": ok, "detail": detail,
                                        "severity": "ok" if ok else severity, "fix": fix,
                                        "t": round(time.time() - self.t0, 1)})

    def log(self, what, **kw):
        with self.lock:
            self.d["log"].append({"t": round(time.time() - self.t0, 1), "what": what, **kw})


def _submit(pool, fn, *a):
    """Run fn in the pool with this thread's context (the engine choice), on any Python version."""
    return pool.submit(contextvars.copy_context().run, fn, *a)


def _snap(run, msg):
    with run.lock:
        return {"kind": "status", "msg": msg, "run": json.loads(json.dumps(run.d, default=str))}


def _wait(run, futs, msg):
    """Yield live snapshots while background work (researcher or validator) runs."""
    while not all(f.done() for f in futs):
        yield _snap(run, msg)
        time.sleep(0.6)


# ------------------------------------------------------------------ 1. frame

FRAME_TOOL = {"name": "frame_research", "description": "Frame the research question for rigorous testing.",
              "input_schema": {"type": "object", "additionalProperties": False, "required": [
                  "research_question", "question_type", "hypothesis", "null_hypothesis", "definitions", "population",
                  "outcome", "falsification", "queries_for", "queries_against", "scholarly_queries", "needs_academic",
                  "has_numeric_claims", "recency_years", "biomedical"],
                  "properties": {
                      "research_question": {"type": "string", "description": "Precise, neutral, answerable version of the question."},
                      "question_type": {"type": "string", "enum": ["causal", "comparative", "prevalence", "correlational", "claim-check", "exploratory"]},
                      "hypothesis": {"type": "string", "description": "H1: a specific, testable claim."},
                      "null_hypothesis": {"type": "string", "description": "H0: the claim that there is no effect / the claim is false."},
                      "definitions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                      "required": ["term", "definition"], "properties": {"term": {"type": "string"}, "definition": {"type": "string"}}}},
                      "population": {"type": "string"}, "outcome": {"type": "string", "description": "What is measured, and how."},
                      "falsification": {"type": "string", "description": "What evidence would refute H1."},
                      "queries_for": {"type": "array", "items": {"type": "string"}, "description": "2-3 neutral web queries."},
                      "queries_against": {"type": "array", "items": {"type": "string"}, "description": "2-3 queries that would find evidence AGAINST H1."},
                      "scholarly_queries": {"type": "array", "items": {"type": "string"}, "description": "2 short keyword queries for a paper database."},
                      "needs_academic": {"type": "boolean"}, "has_numeric_claims": {"type": "boolean"},
                      "biomedical": {"type": "boolean", "description": "Health, medicine, psychology or life-science question."},
                      "recency_years": {"type": ["integer", "null"], "description": "Only if the topic changes fast, else null."}}}}

FRAME_SYS = """You are the lead researcher. Frame the user's question so it can be tested without bias:
neutral wording (no loaded or leading terms), a falsifiable H1 and its H0, operational definitions for key terms,
the population and the measured outcome, and what evidence would refute H1. Plan searches that look for evidence on
BOTH sides. Keep every field short: one sentence, under 30 words. Queries are 3-8 keywords each."""


def _frame_checks(run, f) -> list[str]:
    errs = []
    if not f.get("falsification"):
        errs.append("No falsification criterion: say what evidence would refute H1.")
    if len(f.get("queries_against") or []) < 2:
        errs.append("Fewer than 2 counter-evidence queries: add searches that could find evidence against H1.")
    if not f.get("definitions"):
        errs.append("Key terms are not defined.")
    if f.get("hypothesis", "").strip().lower() == f.get("null_hypothesis", "").strip().lower():
        errs.append("H0 must be the negation of H1.")
    run.check("frame", "Falsifiable, with H0", not any("falsif" in e or "H0" in e for e in errs),
              "H1 can be refuted and H0 is its negation" if not errs else "; ".join(errs))
    run.check("frame", "Searches both sides", len(f.get("queries_against") or []) >= 2,
              f'{len(f.get("queries_against") or [])} counter-evidence queries planned')
    return errs


REVIEW_FRAME = {"name": "review_frame", "description": "Review a research framing.",
                "input_schema": {"type": "object", "additionalProperties": False, "required": ["leading_language", "testable", "issues"],
                                 "properties": {"leading_language": {"type": "boolean", "description": "Does the question or H1 use loaded, leading or one-sided wording?"},
                                                "testable": {"type": "boolean"},
                                                "issues": {"type": "array", "items": {"type": "string"}, "description": "Concrete fixes, max 3."}}}}


def frame(run, question):
    run.stage("frame", "Frame the question")
    fb = ""
    f = None
    for rnd in range(FIX_ROUNDS + 1):
        f = llm._forced(config.ASK_MODEL, FRAME_SYS, [{"role": "user", "content": question + fb}], FRAME_TOOL, 3000)
        if not f.get("queries_for") or not f.get("queries_against") or not f.get("scholarly_queries"):
            run.check("frame", "Search plan complete", False, "framing came back without some search queries",
                      "major", "code filled in plain queries from the question")
            short = question.strip().rstrip("?")[:120]   # a run must never search for nothing
            f["queries_for"] = f.get("queries_for") or [short]
            f["queries_against"] = f.get("queries_against") or [f"{short} no effect", f"{short} evidence against"]
            f["scholarly_queries"] = f.get("scholarly_queries") or [short]
        errs = _frame_checks(run, f)
        rv = llm._forced(config.READ_MODEL, "You are an independent methods reviewer. Be strict but brief.",
                         [{"role": "user", "content": "User question: " + question + "\n\nFraming:\n" + json.dumps(f)}], REVIEW_FRAME, 600)
        run.check("frame", "Neutral wording", not rv.get("leading_language"),
                  "no loaded or leading terms" if not rv.get("leading_language") else "; ".join(rv.get("issues") or [])[:300])
        run.check("frame", "Testable", bool(rv.get("testable")), "H1 can be tested with evidence" if rv.get("testable") else "; ".join(rv.get("issues") or [])[:300])
        if rv.get("leading_language"):
            errs.append("Remove loaded or leading wording: " + "; ".join(rv.get("issues") or []))
        if not rv.get("testable"):
            errs.append("Make H1 testable: " + "; ".join(rv.get("issues") or []))
        if not errs:
            break
        run.bump("frame")
        fb = "\n\nA validator rejected your previous framing:\n- " + "\n- ".join(errs) + "\nFix these."
    run.d["frame"] = f
    run.stage("frame", "Frame the question", "done" if not errs else "flagged", f.get("hypothesis", ""))
    return f


def route(run, f, has_data):
    """Which tools does THIS question need? Decided by code from the framing, with a reason for each."""
    on = {"frame": "always", "read": "always: every source is opened and quoted", "review": "always",
          "grade": "always", "bias": "always", "counter": "always: searching only for support is confirmation bias",
          "web_search": "always", "holdout": "needs 4+ sources: decided after search",
          "signtest": "needs evidence with a direction: decided after reading"}
    if f.get("needs_academic") or f.get("question_type") in ("causal", "comparative", "correlational"):
        on["scholar"] = f'{f.get("question_type")} question: peer-reviewed studies needed'
        on["doi"] = "scholarly sources have DOIs to verify"
    if f.get("has_numeric_claims") or f.get("question_type") in ("prevalence", "claim-check"):
        on["trace"] = "numbers will be cited: trace them to their origin"
    if f.get("biomedical"):
        on["pubmed"] = "health or life-science question: PubMed has the trials and reviews, with indexed study designs"
        on["doi"] = "scholarly sources have DOIs to verify"
    if has_data:
        on["data"] = "you uploaded a dataset"
    run.d["tools"] = [{"key": k, "name": n, "what": w, "on": k in on, "why": on.get(k, "not needed for this question")}
                      for k, n, w in TOOLS]
    return set(on)


# ------------------------------------------------------------------ 2. search

def _web(query_list, stance):
    q = "; ".join(query_list[:3])
    msgs = [{"role": "user", "content": f"Research these searches: {q}\nSummarise in 4-6 bullets what the best sources "
                                          "say, citing each. Prefer primary research, official statistics and reputable outlets."}]
    r = llm._create(model=config.ASK_MODEL, max_tokens=2500, messages=msgs,
                    tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}])
    out = []
    for b in r.content:
        if b.type == "text":
            for c in b.citations or []:
                if c.type == "web_search_result_location":
                    out.append({"kind": "web", "url": c.url, "title": c.title or "", "snippet": c.cited_text or "",
                                "found_by": stance})
    return out


def _key(s):
    return (s.get("doi") or s["url"]).lower().rstrip("/")


def search(run, f, tools, pool):
    """One search round. Called again with new queries if the first round leaves too little usable evidence."""
    prev = run.d["sources"]
    run.stage("search", "Search for and against")
    futs = [_submit(pool, _web, f["queries_for"], "for"), _submit(pool, _web, f["queries_against"], "against")]
    since = dt.date.today().year - f["recency_years"] if f.get("recency_years") else None
    if "scholar" in tools:
        futs += [_submit(pool, scholar.openalex_search, q, 4, since) for q in f["scholarly_queries"][:2]]
    if "pubmed" in tools:
        futs += [_submit(pool, scholar.pubmed_search, q, 4, since) for q in f["scholarly_queries"][:2]]
    yield from _wait(run, futs, "Searching the web and paper databases, for and against…")
    seen, srcs = {_key(s) for s in prev}, []
    for fu in futs:
        try:
            res = fu.result()
        except Exception as e:
            run.log("search error", error=str(e)[:200])
            continue
        for s in res:
            s.setdefault("kind", "paper")
            s.setdefault("found_by", "scholar")
            k = (s.get("doi") or s["url"]).lower().rstrip("/")
            if k and k in seen:
                for x in srcs:   # found by both the supporting and the counter search
                    if (x.get("doi") or x["url"]).lower().rstrip("/") == k and x["found_by"] != s["found_by"]:
                        x["found_by"] = "both"
            elif k:
                seen.add(k)
                srcs.append(s)
    w_for = [s for s in srcs if s["kind"] == "web" and s["found_by"] != "against"]
    w_ag = [s for s in srcs if s["kind"] == "web" and s["found_by"] == "against"]
    web = [x for pair in zip(w_for, w_ag) for x in pair] + w_for[len(w_ag):] + w_ag[len(w_for):]
    web = web[:8]   # interleaved, so the cap can't silently drop one side
    pm = [s for s in srcs if s["kind"] == "paper" and s.get("pmid")]
    oa = [s for s in srcs if s["kind"] == "paper" and not s.get("pmid")]
    papers = ([x for pair in zip(pm, oa) for x in pair] + pm[len(oa):] + oa[len(pm):])[:8]
    new = web + papers
    for i, s in enumerate(new, len(prev) + 1):
        s["id"] = f"S{i}"
        s["site"] = urlparse(s["url"]).netloc.removeprefix("www.")
        s["round"] = run.d.get("search_rounds", 0) + 1
    run.d["search_rounds"] = run.d.get("search_rounds", 0) + 1
    srcs = prev + new
    papers = [s for s in srcs if s["kind"] == "paper"]
    web = [s for s in srcs if s["kind"] == "web"]
    run.d["sources"] = srcs
    if "scholar" in tools and scholar.STATUS.get("openalex", "ok") != "ok":
        run.check("search", "Paper index", False, f"OpenAlex {scholar.STATUS['openalex']}: used Crossref's search instead",
                  "minor", "fallback index; fewer abstracts")
    against = sum(1 for s in srcs if s["found_by"] in ("against", "both"))
    run.check("search", "Counter-evidence searched", against > 0, f"{against} sources came from counter-evidence searches")
    run.check("search", "Enough sources", len(srcs) >= 5, f"{len(srcs)} sources ({len(papers)} papers, {len(web)} web)")
    run.log("searched", queries_for=f["queries_for"], queries_against=f["queries_against"],
            scholarly=f.get("scholarly_queries"), n=len(srcs))
    run.stage("search", "Search for and against", "done", f"{len(srcs)} sources · {len(papers)} papers · {against} from counter-searches")


# ------------------------------------------------------------------ 3. read every source, quote it, check the quote

EFFECTS = ["standardised mean difference", "mean difference", "odds ratio", "risk ratio", "hazard ratio", "correlation"]
YN = {"type": "string", "enum": ["yes", "no", "not stated"]}
EVID_TOOL = {"name": "record_evidence", "description": "Record what this source says about the hypothesis.",
             "input_schema": {"type": "object", "additionalProperties": False, "required": [
                 "relevant", "stance", "finding", "quote", "study_type", "sample_size", "year", "numeric_claim", "limitations"],
                 "properties": {
                     "relevant": {"type": "boolean"},
                     "stance": {"type": "string", "enum": ["supports", "contradicts", "mixed", "neutral"], "description": "Toward H1."},
                     "finding": {"type": "string", "description": "The source's finding in one sentence, your words."},
                     "quote": {"type": "string", "description": "Exact sentence from the text that shows the finding, copied character for character."},
                     "study_type": {"type": "string", "enum": list(STUDY_RANK)},
                     "sample_size": {"type": ["integer", "null"], "description": "Only if stated in the text."},
                     "year": {"type": ["integer", "null"]},
                     "numeric_claim": {"type": ["string", "null"], "description": "A key statistic the source states (e.g. '13% more productive'), or null."},
                     "limitations": {"type": "string", "description": "Main limitation, if stated or obvious (e.g. self-reported, small sample)."},
                     "effect_metric": {"type": "string", "enum": EFFECTS + ["none"], "description": "Only if the text states an effect size WITH a 95% confidence interval for the main outcome; else none."},
                     "effect_value": {"type": ["number", "null"]}, "effect_ci_low": {"type": ["number", "null"]},
                     "effect_ci_high": {"type": ["number", "null"]},
                     "effect_outcome": {"type": "string", "description": "What the effect measures and the comparison, e.g. 'depressive symptoms, per extra hour of use'. Empty if none."},
                     "rob_randomised": YN, "rob_control_group": YN, "rob_blinded": YN, "rob_attrition_reported": YN,
                     "rob_preregistered": YN, "rob_objective_outcome": YN, "rob_conflict_of_interest": YN}}}
EVID_TOOL["input_schema"]["required"] += ["effect_metric", "effect_value", "effect_ci_low", "effect_ci_high", "effect_outcome",
                                          "rob_randomised", "rob_control_group", "rob_blinded", "rob_attrition_reported",
                                          "rob_preregistered", "rob_objective_outcome", "rob_conflict_of_interest"]


def _focus(t: str, cap: int = 24000) -> str:
    """A long paper doesn't fit: keep the opening, the results and the discussion/conclusion."""
    if len(t) <= cap:
        return t
    low = t.lower()
    r = max(low.rfind("\nresults", 0, int(len(t) * .8)), 0) or len(t) // 3
    d = max(low.rfind("\ndiscussion"), low.rfind("\nconclusion"))
    d = d if d > r else int(len(t) * .7)
    return t[:8000] + "\n[...]\n" + t[r:r + 10000] + "\n[...]\n" + t[d:d + 6000]


def risk_of_bias(e: dict) -> dict:
    """A short, transparent checklist (in the spirit of RoB 2 / ROBINS-I, not a substitute). Answers come from the
    model's reading of the text; the scoring is code."""
    a = {k[4:]: e.get(k, "not stated") for k in e if k.startswith("rob_")}
    design = e.get("study_type")
    if design == "expert opinion, news or blog":
        return {"level": "high", "why": ["not a study"], "answers": a}
    probs = [k.replace("_", " ") + ": no" for k in ("control_group", "blinded", "attrition_reported", "preregistered", "objective_outcome")
             if a.get(k) == "no"]
    if a.get("conflict_of_interest") == "yes":
        probs.append("conflict of interest declared")
    if design not in ("randomised experiment", "meta-analysis or systematic review"):
        probs.append("not randomised: confounding possible")
    unknown = sum(1 for v in a.values() if v == "not stated")
    level = "high" if len(probs) >= 3 else "some concerns" if probs or unknown >= 4 else "low"
    if e.get("basis") == "abstract only" and level != "high":
        level, probs = "unclear", ["only the abstract was read: not enough to judge"] + probs
    return {"level": level, "why": probs or ([f"{unknown} items not stated"] if unknown >= 4 else []), "answers": a}


def _full_text(s, text, via, basis):
    """Open-access full text if the index lists one and it is really this paper; otherwise stay on the abstract."""
    if not s.get("oa_url"):
        return text, via, basis
    try:
        p = fetch.load(s["oa_url"]) or fetch.fetch_live(s["oa_url"])
    except Exception:
        return text, via, basis
    words = [w for w in re.findall(r"[a-z]{5,}", (s.get("title") or "").lower())][:6]
    if p.ok and len(p.text) > 4000 and words and sum(w in p.text.lower() for w in words) >= max(2, len(words) - 1):
        fetch.save(p)
        return f'{s["title"]}. {s.get("abstract", "")}\n\n{_focus(p.text)}', f"open-access full text ({p.kind})", "full text"
    return text, via, basis


def read_one(run, s, f):
    """Fetch (web) or use the abstract (papers), extract evidence with a quote, check the quote; retry once."""
    if s["kind"] == "web" and "ncbi.nlm.nih.gov" in s["url"]:   # these pages need JavaScript: use NCBI's API for the same record
        w = scholar.ncbi_lookup(s["url"])
        if w and w.get("abstract"):
            s.update({k: v for k, v in w.items() if k != "url"}, kind="paper")
    if s["kind"] == "paper":
        text = f'{s["title"]}. {s.get("abstract", "")}'
        via = "abstract (PubMed)" if s.get("pmid") else f"abstract ({s.get('index', 'OpenAlex')})"
        basis = "abstract only"
        ft = scholar.pmc_fulltext(s["pmcid"]) if s.get("pmcid") else ""
        if len(ft) > 4000:
            text, via, basis = f"{text}\n\n{_focus(ft)}", "PMC full text (NCBI API)", "full text"
        else:
            text, via, basis = _full_text(s, text, via, basis)
    else:
        basis = "full page"
        p = fetch.load(s["url"]) or fetch.fetch_live(s["url"])
        if p.ok:
            fetch.save(p)
        text = p.text if p.ok else ""
        via = p.via if p.ok else f"could not open ({p.error})"
        s["published"] = p.published
        if not s.get("title"):
            s["title"] = p.title
        if len(text) < 200:   # unreadable paper page: the same paper's abstract from the open index, labelled
            w = scholar.lookup(s["url"], s.get("title", ""))
            if w and w.get("abstract"):
                text = f'{w["title"]}. {w["abstract"]}'
                via = f"abstract via OpenAlex (page: {p.error or 'no text'})"
                basis = "abstract only"
                s["retracted"] = w.get("retracted")
                text, via, basis = _full_text({**w, "id": s["id"]}, text, via, basis)
                s.update({k: w[k] for k in ("title", "year", "doi", "authors", "venue")}, kind_note="abstract only")
    s["via"] = via
    if len(text) < 200:
        return {"source": s["id"], "included": False, "why": "could not read the source", "checks": {}}
    user = (f"H1: {f['hypothesis']}\nPopulation: {f['population']}\nOutcome: {f['outcome']}\n\nSOURCE ({s['site']}):\n"
            + text[:30000])
    sys_ = ("Extract evidence for a systematic review. Copy the quote EXACTLY from the source text. "
            "Judge stance toward H1 only from what the source shows. If irrelevant, set relevant=false.")
    msgs = [{"role": "user", "content": user}]
    e = llm._forced(config.READ_MODEL, sys_, msgs, EVID_TOOL, 900)
    ok, how = quote_on_page(e.get("quote", ""), text)
    retried = False
    if e.get("relevant") and not ok:
        retried = True
        msgs += [{"role": "assistant", "content": json.dumps(e)},
                 {"role": "user", "content": f"Your quote is not in the source word for word: \"{e.get('quote', '')[:200]}\". "
                                             "Copy one exact sentence from the source text."}]
        e = llm._forced(config.READ_MODEL, sys_, msgs, EVID_TOOL, 900)
        ok, how = quote_on_page(e.get("quote", ""), text)
    n_ok = None
    if e.get("sample_size"):
        n_ok = figure_in_text(str(e["sample_size"]), text)[0] != "absent"
    e.update(source=s["id"], checks={"quote_on_source": ok, "sample_size_in_text": n_ok}, retried=retried,
             included=bool(e.get("relevant") and ok), why="" if ok else "quote not found in the source")
    if not e.get("relevant"):
        e["why"] = "not relevant to H1"
    if n_ok is False:
        e["sample_size"] = None  # a number the source doesn't state is dropped
    e["basis"] = basis
    if s.get("indexed_design") and e.get("study_type") != s["indexed_design"]:   # the index knows the design better than a reading
        e["study_type_read"], e["study_type"] = e.get("study_type"), s["indexed_design"]
    e["design_source"] = "PubMed index" if s.get("indexed_design") else "model reading"
    e["rob"] = risk_of_bias(e)
    run.texts[s["id"]] = text
    e["effect"] = checked_effect(e, text)
    if e.get("numeric_claim") and figure_in_text(e["numeric_claim"], text)[0] == "absent":
        e["numeric_claim"] = None
    lost = unsupported_numbers(e.get("finding", ""), text)
    e["checks"]["finding_numbers_in_source"] = not lost
    if lost and ok:   # the paraphrase states a number the source doesn't: use the verified quote instead
        e["finding_was"], e["finding"] = e["finding"], e["quote"]
    return e


def checked_effect(e: dict, text: str) -> dict | None:
    """An effect size is used only if the estimate and both ends of its interval are in the source, and it is sane."""
    if e.get("effect_metric") not in EFFECTS or None in (e.get("effect_value"), e.get("effect_ci_low"), e.get("effect_ci_high")):
        return None
    v, lo, hi = e["effect_value"], e["effect_ci_low"], e["effect_ci_high"]
    stated = all(figure_in_text(f"{abs(x):g}", text)[0] != "absent" for x in (v, lo, hi))
    sane = lo <= v <= hi and lo < hi and (e["effect_metric"] not in stats.RATIO or lo > 0) and \
        (e["effect_metric"] != "correlation" or (-1 < lo and hi < 1))
    e.setdefault("checks", {})["effect_in_source"] = stated and sane
    return {"metric": e["effect_metric"], "value": v, "lo": lo, "hi": hi, "outcome": e.get("effect_outcome", "")} if stated and sane else None


EFFECT_TOOL = {"name": "record_effect", "description": "Record the main effect size for the outcome relevant to H1.",
               "input_schema": {"type": "object", "additionalProperties": False,
                                "required": ["effect_metric", "effect_value", "effect_ci_low", "effect_ci_high", "effect_outcome"],
                                "properties": {"effect_metric": {"type": "string", "enum": EFFECTS + ["none"]},
                                               "effect_value": {"type": ["number", "null"]}, "effect_ci_low": {"type": ["number", "null"]},
                                               "effect_ci_high": {"type": ["number", "null"]}, "effect_outcome": {"type": "string"}}}}


def effect_pass(run, f, pool):
    """Second, focused pass: effect sizes are easy to miss in a general read. Only numbers found in the source survive."""
    todo = [e for e in run.d["evidence"] if e.get("included") and not e.get("effect") and e["source"] in run.texts
            and e.get("study_type") != "expert opinion, news or blog" and "effect_pass" not in e][:10]

    def one(e):
        text = run.texts[e["source"]]
        r = llm._forced(config.READ_MODEL, "Find the single main effect size, WITH its 95% confidence interval, that this source "
                        "reports for the outcome relevant to H1 (e.g. 'SMD -0.23 (95% CI -0.41 to -0.05)', 'OR 1.4 [1.1, 1.8]'). "
                        "Copy the numbers exactly. If the source gives no effect size with an interval, answer none.",
                        [{"role": "user", "content": f"H1: {f['hypothesis']}\n\nSOURCE:\n{text[:30000]}"}], EFFECT_TOOL, 300)
        e["effect_pass"] = True
        e.update({k: r.get(k) for k in ("effect_metric", "effect_value", "effect_ci_low", "effect_ci_high", "effect_outcome")})
        e["effect"] = checked_effect(e, text)
    futs = [_submit(pool, one, e) for e in todo]
    yield from _wait(run, futs, f"Looking for effect sizes with confidence intervals in {len(todo)} studies…")
    run.log("effect pass", looked=len(todo), found=sum(1 for e in todo if e.get("effect")))


REFINE_TOOL = {"name": "refine_search", "description": "Plan a second search round.",
               "input_schema": {"type": "object", "additionalProperties": False,
                                "required": ["why_short", "queries_for", "queries_against", "scholarly_queries"],
                                "properties": {"why_short": {"type": "string", "description": "One sentence: what the first round missed."},
                                               "queries_for": {"type": "array", "items": {"type": "string"}},
                                               "queries_against": {"type": "array", "items": {"type": "string"}},
                                               "scholarly_queries": {"type": "array", "items": {"type": "string"}}}}}


def refine(run, f):
    """Too little usable evidence: the lead looks at what was found and what was rejected, and plans different searches.
    One extra round only (a cap, like every loop here)."""
    srcs = {s["id"]: s for s in run.d["sources"]}
    seen = "\n".join(f"- {srcs[e['source']].get('title', '')[:90]} -> " + ("USED" if e.get("included") else f"not used ({e.get('why')})")
                     for e in run.d["evidence"])
    r = llm._forced(config.ASK_MODEL, "The first search round found too little usable evidence. Plan a second round with DIFFERENT "
                    "queries: other terms, synonyms, the names of key studies or datasets, broader or narrower scope. "
                    "2 queries per list, 3-8 keywords each, still searching both for and against H1.",
                    [{"role": "user", "content": f"Question: {run.d['question']}\nH1: {f['hypothesis']}\nFirst-round queries: "
                                                 f"{f['queries_for'] + f['queries_against'] + f['scholarly_queries']}\nWhat came back:\n{seen}"}],
                    REFINE_TOOL, 800)
    if not (r.get("queries_for") and r.get("queries_against")):
        return None
    run.check("search", "Enough usable evidence", False, f"only {sum(1 for e in run.d['evidence'] if e.get('included'))} usable sources: "
              + r.get("why_short", "")[:160], "major", "second search round with new queries")
    run.bump("search")
    run.log("refined", **{k: r[k] for k in ("queries_for", "queries_against", "scholarly_queries")})
    return {**f, "queries_for": r["queries_for"], "queries_against": r["queries_against"],
            "scholarly_queries": r.get("scholarly_queries") or f["scholarly_queries"]}


def unsupported_numbers(claim: str, support: str) -> list[str]:
    """Numbers stated in `claim` that `support` doesn't state. Ids (E3, D1), small counts and years are ignored."""
    out = []
    for v, kind in numbers_in(re.sub(r"\b[EDSH]\d+[ab]?\b", " ", claim or "")):
        if kind != "digits" or (v == int(v) and (abs(v) <= 12 or 1900 <= v <= 2100)):
            continue
        g = f"{v:g}"
        if figure_in_text(g, support)[0] == "absent" and g not in out:
            out.append(g)
    return out


def validate_source(run, s, e, f):
    """Validator agent, running in parallel with the reader: code checks on each piece of evidence."""
    sid = s["id"]
    if not e.get("checks"):
        run.check("evidence", f"{sid} readable", False, f"{s['site']}: {e.get('why') or 'could not be read'}", "minor", "not used")
        return
    run.check("evidence", f"{sid} quote on source", e["checks"]["quote_on_source"],
              f"{s['site']}: " + ("quote verified word for word" + (" after a retry" if e.get("retried") else "")
                                  if e["checks"]["quote_on_source"] else "quote not found: evidence excluded"),
              "major", "" if e["checks"]["quote_on_source"] else "excluded from synthesis")
    if e.get("included") and e.get("study_type") == "expert opinion, news or blog" and f.get("question_type") in ("causal", "comparative"):
        run.check("evidence", f"{sid} design strength", False, f"{s['site']}: news/blog evidence for a causal question",
                  "minor", "down-weighted in grading")
    if e["checks"].get("finding_numbers_in_source") is False:
        run.check("evidence", f"{sid} numbers in summary", False, f"{s['site']}: the summary stated a number the source doesn't",
                  "major", "summary replaced by the verified quote")
    if e["checks"].get("effect_in_source") is False:
        run.check("evidence", f"{sid} effect size", False, f"{s['site']}: effect size or its interval isn't in the source as stated",
                  "major", "effect size not used")
    if s.get("retracted"):
        run.check("citations", f"{sid} retraction", False, f"{s['site']}: marked RETRACTED in OpenAlex", "blocker", "excluded")
        e["included"] = False
        e["why"] = "retracted paper"
    yr = e.get("year") or s.get("year")
    if f.get("recency_years") and yr and yr < dt.date.today().year - f["recency_years"]:
        run.check("evidence", f"{sid} recency", False, f"{s['site']}: {yr} is older than the {f['recency_years']}-year window",
                  "minor", "flagged as dated")
    if s.get("doi"):
        v = scholar.verify_doi(s["doi"], s["title"])
        s["doi_check"] = v
        if v.get("exists") is None:   # Crossref unreachable: say so, don't call a real paper fake
            run.check("citations", f"{sid} DOI verified", False, f"{v.get('doi')}: Crossref unreachable ({v.get('error')})",
                      "minor", "kept, marked unverified")
            return
        okd = bool(v.get("exists")) and v.get("title_match") is not False
        run.check("citations", f"{sid} DOI verified", okd,
                  f"{v.get('doi')}: " + ("exists in Crossref, title matches" if okd else
                                         "does not exist in Crossref" if not v.get("exists") else "title doesn't match the DOI"),
                  "major", "" if okd else "citation excluded")
        if not okd:
            e["included"] = False
            e["why"] = "DOI does not exist or doesn't match the title"


def read_all(run, f, tools, pool, vpool):
    run.stage("read", "Read and quote every source")
    srcs = run.d["sources"]
    read = {e["source"] for e in run.d["evidence"]}
    futs = {_submit(pool, read_one, run, s, f): s for s in srcs if s["id"] not in read}
    vfuts, done, t_read = [], set(), time.time()
    while len(done) < len(futs):
        late = time.time() - t_read > READ_BUDGET
        for fu, s in futs.items():
            if fu not in done and late and not fu.done():   # a source that won't load doesn't hold up the research
                done.add(fu)
                fu.cancel()
                e = {"source": s["id"], "included": False, "why": f"too slow to load (>{READ_BUDGET}s)", "checks": {}}
                with run.lock:
                    run.d["evidence"].append(e)
                vfuts.append(_submit(vpool, validate_source, run, s, e, f))
            elif fu.done() and fu not in done:
                done.add(fu)
                try:
                    e = fu.result()
                except Exception as ex:
                    e = {"source": s["id"], "included": False, "why": f"error: {type(ex).__name__}", "checks": {}}
                with run.lock:
                    run.d["evidence"].append(e)
                vfuts.append(_submit(vpool, validate_source, run, s, e, f))   # the validator starts immediately
        yield _snap(run, f"Reading sources ({len(done)}/{len(futs)}) while the validator checks each one…")
        time.sleep(0.5)
    yield from _wait(run, vfuts, "Validator finishing citation checks…")
    order = {s["id"]: i for i, s in enumerate(srcs)}
    run.d["evidence"].sort(key=lambda e: order.get(e["source"], 99))
    inc = [e for e in run.d["evidence"] if e.get("included")]
    for i, e in enumerate(inc, 1):
        e["eid"] = f"E{i}"
    run.stage("read", "Read and quote every source", "done",
              f"{len(inc)} of {len(srcs)} sources kept · every kept quote verified on the source")


BLIND_TOOL = {"name": "classify_quotes", "description": "Classify what each quote shows about H1.",
              "input_schema": {"type": "object", "additionalProperties": False, "required": ["items"],
                               "properties": {"items": {"type": "array", "items": {
                                   "type": "object", "additionalProperties": False, "required": ["id", "stance"],
                                   "properties": {"id": {"type": "string"},
                                                  "stance": {"type": "string", "enum": ["supports", "contradicts", "mixed", "neutral"]}}}}}}}


def blind_stance(run, f):
    """A quote being on the page doesn't prove it supports the claim. A second, different model sees ONLY H1 and the
    verified quotes (not the reader's verdicts) and classifies each. Opposite readings are not counted for either side."""
    inc = [e for e in run.d["evidence"] if e.get("included")]
    if not inc:
        return
    try:
        r = llm._forced(config.ASK_MODEL, "For each quote, say what the quote ALONE shows about H1. "
                        "neutral = it doesn't bear on H1 either way.",
                        [{"role": "user", "content": f"H1: {f['hypothesis']}\n\n" + "\n".join(
                            f'{e["eid"]}: "{e["quote"][:500]}"' for e in inc)}], BLIND_TOOL, 1200)
    except Exception as ex:
        run.check("evidence", "Blind second read", False, f"could not run ({type(ex).__name__})", "minor", "stances unconfirmed")
        return
    second = {i.get("id"): i.get("stance") for i in r.get("items", [])}
    agree = flipped = 0
    for e in inc:
        b = second.get(e["eid"])
        e["stance_second"] = b
        if b is None:
            continue
        if {e["stance"], b} == {"supports", "contradicts"}:
            flipped += 1
            run.check("evidence", f"{e['eid']} stance disputed", False,
                      f"reader said '{e['stance']}', blind second reader said '{b}' from the same quote",
                      "major", "counted for neither side")
            e["stance_reader"], e["stance"] = e["stance"], "mixed"
        elif e["stance"] == b or {e["stance"], b} <= {"mixed", "neutral"}:
            agree += 1
        elif e["stance"] in ("supports", "contradicts"):
            run.check("evidence", f"{e['eid']} stance needs context", False,
                      f"reader said '{e['stance']}'; the quote alone reads as '{b}'", "minor", "kept; shown on the evidence card")
    run.d["analysis_pre"] = {"second_read_agree": agree, "second_read_n": len(inc), "second_read_opposite": flipped}
    run.check("evidence", "Blind second read", flipped == 0,
              f"{agree} of {len(inc)} stances confirmed by a second model that saw only the quotes; {flipped} opposite", "major")


# ------------------------------------------------------------------ 4. trace numeric claims (Patient Zero)

def trace_claims(run, f, pool):
    run.stage("trace", "Trace statistics to their origin")
    srcs = {s["id"]: s for s in run.d["sources"]}
    cands = [e for e in run.d["evidence"] if e.get("included") and e.get("numeric_claim")
             and srcs[e["source"]]["kind"] == "web" and first_figure(e["numeric_claim"])][:2]

    def one(e):
        s = srcs[e["source"]]
        t = None
        for ev in trace.check_citation(e["quote"], s["url"], first_figure(e["numeric_claim"]), max_pages=3, budget=70):
            t = ev["trail"]
        return e, t
    futs = [_submit(pool, one, e) for e in cands]
    yield from _wait(run, futs, "Tracing cited statistics back to their origin…")
    for fu in futs:
        try:
            e, t = fu.result()
        except Exception as ex:
            run.log("trace error", error=str(ex)[:200])
            continue
        v = t["verdict"]
        e["trace"] = {"verdict": v["label"], "bucket": v["bucket"], "pages": [(s["page"] or {}).get("domain") for s in t["steps"]],
                      "trail_id": t["id"]}
        good = v["bucket"] == "match" or v["key"] == "original"
        run.check("trace", f"{e['source']} statistic traced", good,
                  f"“{e['numeric_claim'][:60]}”: {v['label']}", "major" if v["bucket"] in ("nowhere", "changed") else "minor",
                  "" if good else "down-weighted: the number's origin could not be confirmed")
        if not good:
            e["weight_note"] = "statistic not traced to an original"
    run.stage("trace", "Trace statistics to their origin", "done", f"{len(cands)} statistics traced")


# ------------------------------------------------------------------ 5. hold-out split, sign test, data test

def _one_per_study(ev):
    seen, out = set(), []
    for e in ev:
        k = e.get("study", e.get("eid") or e["source"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


def _dir(ev):
    s = sum(1 for e in ev if e["stance"] == "supports")
    c = sum(1 for e in ev if e["stance"] == "contradicts")
    n = len(ev)
    return s, c, ((s - c) / n if n else 0.0)


DUP_TOOL = {"name": "group_studies", "description": "Group evidence items that report the SAME underlying study or dataset.",
            "input_schema": {"type": "object", "additionalProperties": False, "required": ["groups"],
                             "properties": {"groups": {"type": "array", "description": "Only groups of 2+ items; omit unique items.",
                                                       "items": {"type": "object", "additionalProperties": False, "required": ["ids", "study"],
                                                                 "properties": {"ids": {"type": "array", "items": {"type": "string"}},
                                                                                "study": {"type": "string"}}}}}}}


def dedupe_studies(run, inc, srcs):
    """Several articles about one trial are one piece of evidence, not several. A model groups them; code checks the ids."""
    if len(inc) < 2:
        return
    table = "\n".join(f"{e['eid']}: {srcs[e['source']]['site']}: {e['finding']}" for e in inc)
    try:
        g = llm._forced(config.READ_MODEL, "Identify evidence items that report the same underlying study, trial or dataset "
                        "(e.g. a paper and news articles about it). Different studies by the same authors are NOT the same.",
                        [{"role": "user", "content": table}], DUP_TOOL, 600)
    except Exception as ex:
        run.log("dedupe error", error=str(ex)[:200])
        return
    ids = {e["eid"] for e in inc}
    taken = set()
    for grp in g.get("groups", []):
        members = [i for i in grp["ids"] if i in ids and i not in taken]   # unknown or repeated ids are ignored
        if len(members) < 2:
            continue
        taken.update(members)
        for e in inc:
            if e["eid"] in members:
                e["study"] = members[0]
        run.check("analysis", "Independent studies", False, f"{', '.join(members)} report the same study ({grp['study'][:70]})",
                  "minor", "counted once; kept on the same side of the hold-out split")


def split_and_test(run, f):
    run.stage("analysis", "Hold out a validation set; test the hypothesis")
    inc = [e for e in run.d["evidence"] if e.get("included")]
    dedupe_studies(run, inc, {s["id"]: s for s in run.d["sources"]})
    for e in inc:   # deterministic split by study: same question + study -> same set (reproducible, no leakage)
        h = int(hashlib.sha1((run.d["question"] + e.get("study", e["source"])).encode()).hexdigest(), 16)
        e["set"] = "validation" if h % 10 < 3 else "discovery"
    if len(inc) >= 4 and not any(e["set"] == "validation" for e in inc):
        inc[-1]["set"] = "validation"
    if len(inc) >= 4 and not any(e["set"] == "discovery" for e in inc):
        inc[0]["set"] = "discovery"
    disc = [e for e in inc if e["set"] == "discovery"]
    val = [e for e in inc if e["set"] == "validation"]
    s, c, _ = _dir(_one_per_study(inc))
    p = stats.binom_two_sided(s, s + c) if s + c else 1.0
    w_s = sum(STUDY_RANK.get(e["study_type"], 1) for e in inc if e["stance"] == "supports")
    w_c = sum(STUDY_RANK.get(e["study_type"], 1) for e in inc if e["stance"] == "contradicts")
    run.d["analysis"] = {"supports": s, "contradicts": c, "studies": len(_one_per_study(inc)),
                         "mixed": sum(1 for e in _one_per_study(inc) if e["stance"] in ("mixed", "neutral")),
                         "sign_test_p": p, "weighted_supports": w_s, "weighted_contradicts": w_c,
                         "discovery": len(disc), "validation": len(val)}
    run.check("analysis", "Validation set held out", len(val) > 0 or len(inc) < 4,
              f"{len(disc)} discovery · {len(val)} held out, unseen by the synthesis")
    run.check("analysis", "Sign test (vote count)", True, f"{s} studies support vs {c} contradict (each study counted once) · "
              f"exact two-sided p = {p:.3g} · direction only: ignores effect size and study size", "ok")
    run.d["analysis"].update(run.d.pop("analysis_pre", {}))
    lead = (s > c) - (s < c)   # does dropping any single study change which side leads?
    fragile = any(((s - (st == "supports")) > (c - (st == "contradicts"))) - ((s - (st == "supports")) < (c - (st == "contradicts"))) != lead
                  for st in ([e["stance"] for e in _one_per_study(inc)] if s + c else []))
    run.d["analysis"]["vote_fragile"] = fragile
    if s + c:
        run.check("analysis", "Vote count sensitivity", not fragile, "the leading side stays ahead when any one study is removed"
                  if not fragile else "removing one study changes which side leads", "minor")
    run.stage("analysis", "Hold out a validation set; test the hypothesis", "done",
              f"{s} for · {c} against · sign test p = {p:.3g} · {len(val)} held out")


POOL_TOOL = {"name": "group_effects", "description": "Group effect sizes that can be pooled.",
             "input_schema": {"type": "object", "additionalProperties": False, "required": ["groups"],
                              "properties": {"groups": {"type": "array", "items": {
                                  "type": "object", "additionalProperties": False, "required": ["ids", "outcome"],
                                  "properties": {"ids": {"type": "array", "items": {"type": "string"}}, "outcome": {"type": "string"}}}}}}}


def pool_effects(run, f):
    """Meta-analysis where it is honest: only effect sizes verified in the source, same measure, same outcome, one per
    study. A model proposes which effects share an outcome; code checks the rest and does the arithmetic."""
    every = _one_per_study([e for e in run.d["evidence"] if e.get("included") and e.get("effect")])
    a = run.d["analysis"]
    a["effects"] = [{"id": e["eid"], **e["effect"], "design": e["study_type"]} for e in every]   # shown as reported, pooled or not
    a["effects_found"] = len(every)
    # published meta-analyses are shown, never re-pooled: their trials overlap, so averaging them counts studies twice
    inc = [e for e in every if e["study_type"] != "meta-analysis or systematic review"]
    if len(inc) < 2:
        a["pooled"] = None
        metas = len(every) - len(inc)
        run.check("analysis", "Meta-analysis", False, f"{len(inc)} primary study states an effect size with a 95% CI: nothing to pool"
                  + (f"; {metas} published meta-analysis estimate(s) shown as reported" if metas else ""), "minor",
                  "effect sizes shown as reported; vote count for direction")
        return
    table = "\n".join(f"{e['eid']}: {e['effect']['metric']} = {e['effect']['value']} [{e['effect']['lo']}, {e['effect']['hi']}] "
                      f"for: {e['effect']['outcome']} ({e['finding'][:140]})" for e in inc)
    try:
        g = llm._forced(config.ASK_MODEL, "Group effect sizes ONLY if they use the same measure, the same kind of outcome and "
                        "the same comparison, in the same direction, so that averaging them is meaningful. When in doubt, don't group.",
                        [{"role": "user", "content": f"H1: {f['hypothesis']}\n\n{table}"}], POOL_TOOL, 600)
    except Exception as ex:
        run.log("pool error", error=str(ex)[:200])
        g = {"groups": []}
    by = {e["eid"]: e for e in inc}
    best = None
    for grp in g.get("groups", []):
        ids = [i for i in dict.fromkeys(grp.get("ids", [])) if i in by]
        metrics = {by[i]["effect"]["metric"] for i in ids}
        if len(ids) < 2 or len(metrics) != 1:   # code refuses mixed measures, whatever the model says
            continue
        res = stats.pool(metrics.pop(), [{"id": i, **{k: by[i]["effect"][k] for k in ("value", "lo", "hi")}} for i in ids])
        res["outcome"] = grp.get("outcome", "")
        res["studies"] = [{"id": i, **by[i]["effect"]} for i in ids]
        if not best or res["k"] > best["k"]:
            best = res
    a["pooled"] = best
    if not best:
        run.check("analysis", "Meta-analysis", False, f"{len(inc)} effect sizes found, but they measure different things: not pooled",
                  "minor", "vote count only")
        return
    run.check("analysis", "Meta-analysis", True, f"{best['k']} studies pooled ({best['metric']}, random effects): "
              f"{best['estimate']:.2f} [{best['ci'][0]:.2f}, {best['ci'][1]:.2f}], I² = {best['i2']:.0f}%", "ok")
    if "robust" in best:
        run.check("analysis", "Leave-one-out sensitivity", best["robust"],
                  "the pooled result holds when any one study is removed" if best["robust"] else
                  "removing one study changes whether the pooled interval includes no effect", "major",
                  "" if best["robust"] else "certainty downgraded")


CONF_TOOL = {"name": "configure_test", "description": "Configure the statistical test for this dataset and hypothesis.",
             "input_schema": {"type": "object", "additionalProperties": False,
                              "required": ["test", "value_col", "group_col", "id_col", "x_col", "y_col", "reason"],
                              "properties": {"test": {"type": "string", "enum": ["welch", "paired", "pearson"]},
                                             "value_col": {"type": ["string", "null"]}, "group_col": {"type": ["string", "null"]},
                                             "id_col": {"type": ["string", "null"]}, "x_col": {"type": ["string", "null"]},
                                             "y_col": {"type": ["string", "null"]}, "reason": {"type": "string"}}}}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def data_test(run, f, csv_text):
    """The model configures the test; code checks the configuration, runs it, and the validator checks the design."""
    run.stage("data", "Analyse your data")
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    cols = list(rows[0].keys()) if rows else []
    head = "\n".join(",".join(str(r[c]) for c in cols) for r in rows[:8])
    fb = ""
    res = cfg = None
    for rnd in range(FIX_ROUNDS + 1):
        cfg = llm._forced(config.ASK_MODEL, "Choose the right statistical test for the hypothesis and dataset.",
                          [{"role": "user", "content": f"H1: {f['hypothesis']}\nColumns: {cols}\nFirst rows:\n{head}{fb}"}], CONF_TOOL, 500)
        problems = []
        for k in ("value_col", "group_col", "id_col", "x_col", "y_col"):
            if cfg.get(k) and cfg[k] not in cols:
                problems.append(f"column {cfg[k]!r} does not exist")
        if not problems and cfg["test"] in ("welch", "paired"):
            groups = sorted({r[cfg["group_col"]] for r in rows}) if cfg.get("group_col") else []
            if len(groups) != 2:
                problems.append(f"need exactly 2 groups in {cfg.get('group_col')}, found {len(groups)}")
            else:
                a = [(r.get(cfg.get("id_col") or "", ""), _num(r[cfg["value_col"]])) for r in rows if r[cfg["group_col"]] == groups[0]]
                b = [(r.get(cfg.get("id_col") or "", ""), _num(r[cfg["value_col"]])) for r in rows if r[cfg["group_col"]] == groups[1]]
                a, b = [x for x in a if x[1] is not None], [x for x in b if x[1] is not None]  # blank or text cells are skipped
                ids_a, ids_b = [i for i, _ in a if i], [i for i, _ in b if i]
                repeated = bool(ids_a) and sorted(ids_a) == sorted(ids_b)
                if cfg["test"] == "welch" and repeated:
                    problems.append(f"each {cfg['id_col']} appears in both groups: a paired design. Use the paired test.")
                if cfg["test"] == "paired" and not repeated:
                    problems.append("paired test needs the same ids in both groups")
                if not problems:
                    if cfg["test"] == "paired":
                        da, db = dict(a), dict(b)
                        keys = sorted(da, key=str)
                        res = stats.paired_t([da[k] for k in keys], [db[k] for k in keys])
                    else:
                        res = stats.welch_t([v for _, v in a], [v for _, v in b])
                    res["groups"] = groups
                    res["points"] = [{"id": i, "group": groups[0], "value": v} for i, v in a][:500] + \
                                    [{"id": i, "group": groups[1], "value": v} for i, v in b][:500]   # for the chart
        elif not problems:
            xy = [(_num(r[cfg["x_col"]]), _num(r[cfg["y_col"]])) for r in rows]
            x, y = zip(*[(a, b) for a, b in xy if a is not None and b is not None])
            res = stats.pearson(x, y)
            res["points"] = [{"x": a, "y": b} for a, b in zip(x, y)][:1000]
        run.check("data", f"Test configuration (round {rnd + 1})", not problems,
                  f"{cfg['test']}: {cfg.get('reason', '')[:120]}" if not problems else "; ".join(problems),
                  "blocker", "" if not problems else "sent back to the researcher")
        if not problems:
            break
        run.bump("data")
        res = None
        fb = "\n\nThe validator rejected your configuration:\n- " + "\n- ".join(problems)
    if res:
        small = min(res["n"]) < 10
        run.check("data", "Sample size", not small, f"n = {res['n']}" + (": small sample, low power" if small else ""), "minor")
        run.check("data", "Effect size reported", True, f"d = {res.get('effect_d', res.get('r', 0)):.2f}", "ok")
    run.d["data_test"] = {"config": cfg, "result": res}
    run.stage("data", "Analyse your data", "done" if res else "flagged",
              (f"{res['test']}: p = {res['p']:.3g}" if res else "could not configure a valid test"))


# ------------------------------------------------------------------ 6. synthesize (discovery set), validate, review, fix

SYN_TOOL = {"name": "synthesize", "description": "Write the conclusion from the evidence table.",
            "input_schema": {"type": "object", "additionalProperties": False,
                             "required": ["verdict", "answer", "claims", "limitations", "would_change_mind"],
                             "properties": {
                                 "verdict": {"type": "string", "enum": ["supported", "refuted", "mixed", "insufficient"], "description": "Verdict on H1."},
                                 "answer": {"type": "string", "description": "2-3 sentence answer, calibrated to the evidence."},
                                 "claims": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["text", "evidence"],
                                            "properties": {"text": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}, "description": "Evidence ids like E2 (or D1 for the user's data)."}}}},
                                 "limitations": {"type": "array", "items": {"type": "string"}},
                                 "would_change_mind": {"type": "string"}}}}

REVIEW_TOOL = {"name": "peer_review", "description": "Review the conclusion like a strict, fair peer reviewer.",
               "input_schema": {"type": "object", "additionalProperties": False, "required": ["issues"],
                                "properties": {"issues": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "required": ["severity", "problem", "fix"],
                                               "properties": {"severity": {"type": "string", "enum": ["blocker", "major", "minor"]},
                                                              "problem": {"type": "string"}, "fix": {"type": "string"}}}}}}}

REVIEW_SYS = """You are the validator agent: an independent, strict, fair peer reviewer. Check the conclusion against the
evidence table ONLY. Flag: claims not supported by the cited evidence; causal language from non-experimental evidence;
ignoring contradicting evidence; generalising beyond the population; overconfidence vs the evidence quality; missing
limitations; one-sided or biased framing. Blocker = the conclusion is wrong or misleading. Return no issues if it is sound."""


def _review_with(provider, model, content):
    config.ENGINE.set(provider)   # this worker thread's context only
    return llm._forced(model, REVIEW_SYS, [{"role": "user", "content": content}], REVIEW_TOOL, 1200)


def peer_review(content: str) -> tuple[dict, str]:
    """A panel of two reviewers, neither of them the model that wrote the conclusion: an open model on Groq (a different
    model family) and a different Claude model. An issue raised by either counts. Returns (review, reviewer names)."""
    panel = ([("groq", config.GROQ_ASK_MODEL)] if config.groq_key() else []) + [("anthropic", config.REVIEW_MODEL)]
    issues, who = [], []
    with ThreadPoolExecutor(len(panel)) as ex:
        futs = [(m, _submit(ex, _review_with, pv, m, content)) for pv, m in panel]
        for m, fu in futs:
            try:
                got = fu.result().get("issues") or []
            except Exception:
                continue   # a reviewer that is down or rate-limited is left out, and not named
            who.append(m)
            issues += [{**i, "by": m} for i in got if i.get("problem")]
    if not who:
        raise RuntimeError("no reviewer available")
    return {"issues": issues}, " + ".join(who)


def conclusion_problems(syn: dict, a: dict, data: dict | None) -> list[str]:
    """Checks on the conclusion that need no model: the label must match the evidence counts, and limits must be stated."""
    out = []
    s, c, pl = a.get("supports", 0), a.get("contradicts", 0), a.get("pooled") or {}
    backed = bool(data and data.get("p", 1) < 0.05) or bool(pl.get("excludes_null"))
    if syn.get("verdict") == "supported" and s <= c and not backed:
        out.append(f"verdict 'supported' but only {s} studies support H1 against {c}: use 'mixed' or 'insufficient'")
    if syn.get("verdict") == "refuted" and c <= s and not backed:
        out.append(f"verdict 'refuted' but only {c} studies contradict H1 against {s}: use 'mixed' or 'insufficient'")
    if not [x for x in syn.get("limitations") or [] if x.strip()]:
        out.append("no limitations stated: every conclusion from a handful of sources has some")
    return out


def _table(ev, srcs):
    return "\n".join(f"{e['eid']} [{e['stance']}] {e['study_type']}, n={e.get('sample_size')}, {e.get('year') or srcs[e['source']].get('year')}, "
                     f"{srcs[e['source']]['site']}, read from {e.get('basis', 'page')}, risk of bias {(e.get('rob') or {}).get('level', '?')}"
                     + (f", effect {e['effect']['metric']} {e['effect']['value']} [{e['effect']['lo']}, {e['effect']['hi']}]" if e.get("effect") else "")
                     + f": {e['finding']} (quote: \"{e['quote'][:300]}\")"
                     + (f" [statistic trace: {e['trace']['verdict']}]" if e.get("trace") else "") for e in ev)


def synthesize(run, f, pool, vpool):
    run.stage("synthesis", "Synthesize from the discovery set")
    srcs = {s["id"]: s for s in run.d["sources"]}
    inc = [e for e in run.d["evidence"] if e.get("included")]
    disc = [e for e in inc if e.get("set") == "discovery"] or inc
    ids = {e["eid"] for e in disc}
    a = run.d["analysis"]
    dt_ = run.d.get("data_test") or {}
    extra = ""
    if dt_.get("result"):
        r = dt_["result"]
        dirn = (f"mean difference ({r['groups'][0]} minus {r['groups'][1]}) = {r['diff']:+.3g}" if r.get("groups")
                else f"r = {r.get('r', 0):+.2f}")
        extra = (f"\nD1 (the user's own data, cite as D1): {r['test']}, {dirn}, p = {r['p']:.4g}, "
                 f"effect size = {r.get('effect_d', r.get('r', 0)):.2f}, n = {r['n']}")
        ids = ids | {"D1"}
    head = (f"Question: {f['research_question']}\nH1: {f['hypothesis']}\nH0: {f['null_hypothesis']}\nPopulation: {f['population']}\n"
            f"Vote count on all included evidence: {a['supports']} for, {a['contradicts']} against, sign test p = {a['sign_test_p']:.3g}")
    pl = a.get("pooled")
    if pl:
        head += (f"\nMeta-analysis (random effects, {pl['k']} studies: {', '.join(pl['ids'])}; {pl['metric']} for {pl['outcome']}): "
                 f"{pl['estimate']:.2f} [95% CI {pl['ci'][0]:.2f}, {pl['ci'][1]:.2f}], I2 = {pl['i2']:.0f}%; no effect = {pl['null']:g}")
    base = f"{head}{extra}\n\nEVIDENCE (discovery set; cite ids):\n{_table(disc, srcs)}"
    fb, syn, issues = "", None, []
    for rnd in range(FIX_ROUNDS + 1):
        syn = llm._forced(config.ASK_MODEL, "You are the lead researcher. Conclude only what the evidence supports. "
                          "Every claim must cite evidence ids from the table.", [{"role": "user", "content": base + fb}], SYN_TOOL, 1500)
        # code check: every claim cites real, included, discovery-set evidence
        bad = [c["text"][:80] for c in syn.get("claims", []) if not c.get("evidence") or not set(c["evidence"]) <= ids]
        rows = {e["eid"]: f'{e["finding"]} {e["quote"]} {e.get("numeric_claim") or ""} {e.get("sample_size") or ""} {e.get("effect") or ""}' for e in disc}
        rows["D1"] = extra
        loose_nums = [(c["text"][:70], n) for c in syn.get("claims", []) if set(c.get("evidence") or []) <= ids
                      for n in [unsupported_numbers(c["text"], " ".join(rows.get(i, "") for i in c["evidence"]) + " " + head)] if n]
        run.check("synthesis", f"Numbers match cited evidence (round {rnd + 1})", not loose_nums,
                  "every number in every claim is in the evidence it cites" if not loose_nums else
                  f"{loose_nums[0][1]} not in the cited evidence: “{loose_nums[0][0]}…”", "blocker",
                  "" if not loose_nums else "sent back to the researcher")
        bad += [f"{t}… states {', '.join(n)}, which the cited evidence does not contain" for t, n in loose_nums]
        cp = conclusion_problems(syn, a, dt_.get("result"))
        run.check("synthesis", f"Verdict matches the counts; limits stated (round {rnd + 1})", not cp,
                  "; ".join(cp) or "label agrees with the evidence counts and limitations are stated", "blocker",
                  "" if not cp else "sent back to the researcher")
        bad += cp
        run.check("synthesis", f"Every claim cited (round {rnd + 1})", not bad,
                  "all claims cite verified evidence" if not bad else f"{len(bad)} claim(s) cite nothing or unknown ids: {bad[0]}",
                  "blocker", "" if not bad else "sent back to the researcher")
        fut = _submit(vpool, peer_review, base + "\n\nCONCLUSION TO REVIEW:\n" + json.dumps(syn))
        yield from _wait(run, [fut], f"Validator agent (a different model) peer-reviewing the conclusion (round {rnd + 1})…")
        rv, who = fut.result()
        run.d["models"]["reviewer"] = who
        issues = [i for i in (rv.get("issues") or []) if i.get("problem")]
        serious = [i for i in issues if i["severity"] in ("blocker", "major")]
        for i in issues:
            run.check("review", f"Peer review (round {rnd + 1}) · {i.get('by', who).split('/')[-1]}", False, i["problem"][:220], i["severity"],
                      "sent back to the researcher" if i["severity"] != "minor" else "noted as a limitation")
        if not issues:
            run.check("review", f"Peer review (round {rnd + 1})", True, f"no issues: conclusion matches the evidence (reviewer: {who})", "ok")
        if not bad and not serious:
            break
        run.bump("synthesis")
        fb = ("\n\nThe validator rejected your previous conclusion. Fix every point:\n- "
              + "\n- ".join([f"Claim not backed by its citations: {b}" for b in bad] + [f"{i['problem']} -> {i['fix']}" for i in serious]))
    syn["unresolved"] = [i for i in issues if i["severity"] in ("blocker", "major")] + \
                        [{"severity": "blocker", "problem": b, "fix": ""} for b in bad]
    syn["minor"] = [i["problem"] for i in issues if i["severity"] == "minor"]
    run.d["synthesis"] = syn
    run.stage("synthesis", "Synthesize from the discovery set", "done" if not syn["unresolved"] else "flagged",
              f"H1 {syn['verdict']}")

    # test the conclusion on the held-out validation set
    val = [e for e in inc if e.get("set") == "validation"]
    if val:
        _, _, dv = _dir(_one_per_study(val))
        _, _, dd = _dir(_one_per_study(disc))
        want = {"supported": 1, "refuted": -1}.get(syn["verdict"], 0)
        agree = (want == 0 and abs(dv) < .5) or (want != 0 and dv * want > 0)
        nv = len(_one_per_study(val))
        run.d["analysis"]["validation_studies"] = nv
        if nv < 2:   # one held-out study can't confirm or refute anything
            run.d["analysis"]["validation_agrees"] = None
            run.check("validation", "Conclusion holds on held-out evidence", False,
                      f"only {nv} held-out study: too few to test the conclusion", "minor", "reported as not testable")
            return
        run.d["analysis"]["validation_agrees"] = agree
        run.d["analysis"]["direction_discovery"], run.d["analysis"]["direction_validation"] = round(dd, 2), round(dv, 2)
        run.check("validation", "Conclusion holds on held-out evidence", agree,
                  f"held-out evidence direction {dv:+.2f} vs verdict '{syn['verdict']}'", "major",
                  "" if agree else "certainty downgraded: conclusion not robust")


# ------------------------------------------------------------------ 7. grade, bias audit, report

def grade(run, f):
    srcs = {s["id"]: s for s in run.d["sources"]}
    inc = [e for e in run.d["evidence"] if e.get("included")]
    syn, a = run.d["synthesis"], run.d["analysis"]
    best = max([STUDY_RANK.get(e["study_type"], 1) for e in inc] or [0])
    level = 4 if best >= 4 else 3 if best == 3 else 2 if best == 2 else 1
    why = [f"best design: {max(inc, key=lambda e: STUDY_RANK.get(e['study_type'], 1))['study_type']}" if inc else "no usable evidence"]
    res = (run.d.get("data_test") or {}).get("result")
    if res:   # the user's own data counts as evidence: a controlled comparison, downgraded below if small
        level = max(level, 3)
        why.append(f"your data: {res['test']}, p = {res['p']:.2g}")
        if min(res["n"]) < 30:
            level -= 1; why.append(f"your data is small (n = {min(res['n'])})")
    if syn["verdict"] in ("supported", "refuted") and a["sign_test_p"] > 0.05 and not (res and res["p"] < 0.05) \
            and not (a.get("pooled") or {}).get("excludes_null"):
        level -= 1; why.append("direction of evidence not significant (sign test)")
    if syn["verdict"] == "insufficient" and level > 2:   # the evidence doesn't answer the question
        level = 2; why.append("the evidence found doesn't directly answer the question")
    if syn["verdict"] == "mixed":   # GRADE: inconsistency across studies lowers certainty
        level -= 1; why.append("studies disagree (inconsistency)")
    if a.get("validation_agrees") is False:
        level -= 1; why.append("held-out evidence disagrees")
    top = [e for e in inc if STUDY_RANK.get(e["study_type"], 1) == best]
    if top and all((e.get("rob") or {}).get("level") == "high" for e in top):
        level -= 1; why.append("the strongest studies are at high risk of bias")
    pl = a.get("pooled")
    if pl:
        why.append(f"meta-analysis of {pl['k']} studies: {pl['estimate']:.2f} [{pl['ci'][0]:.2f}, {pl['ci'][1]:.2f}], I² {pl['i2']:.0f}%")
        if syn["verdict"] in ("supported", "refuted") and not pl["excludes_null"]:
            level -= 1; why.append("pooled interval includes no effect (imprecision)")
        if pl.get("robust") is False:
            level -= 1; why.append("pooled result depends on a single study")
    if inc and all(e.get("basis") == "abstract only" for e in inc):
        level -= 1; why.append("every source was read from its abstract only")
    if any(e.get("weight_note") for e in inc):
        level -= 1; why.append("a key statistic couldn't be traced to its origin")
    if syn.get("unresolved"):
        level -= 1; why.append("peer-review issues unresolved")
    if len(inc) < 4:
        level -= 1; why.append(f"only {len(inc)} usable published source{'s' * (len(inc) != 1)}")
    level = max(1, min(4, level))
    run.d["grade"] = {"level": level, "label": {4: "High", 3: "Moderate", 2: "Low", 1: "Very low"}[level], "why": why}
    run.check("grade", "Certainty graded", True, f"{run.d['grade']['label']}: " + "; ".join(why), "ok")


def bias_audit(run, f):
    srcs = run.d["sources"]
    inc = [e for e in run.d["evidence"] if e.get("included")]
    by = {s["id"]: s for s in srcs}
    doms = {by[e["source"]]["site"] for e in inc}
    papers = sum(1 for e in inc if by[e["source"]]["kind"] == "paper")
    commercial = sum(1 for e in inc if any(k in by[e["source"]]["site"] for k in (".io", "blog", "hubspot", "medium.com")))
    a = run.d["analysis"]
    checks = [
        ("Source diversity", len(doms) >= 4, f"{len(doms)} different sites among kept evidence"),
        ("Peer-reviewed share", papers >= 2 or f.get("question_type") not in ("causal", "comparative", "correlational"),
         f"{papers} of {len(inc)} kept sources are papers"),
        ("Both sides searched", any(s["found_by"] in ("against", "both") for s in srcs),
         f'{sum(1 for s in srcs if s["found_by"] in ("against", "both"))} sources came from counter-evidence searches'),
        ("Contradicting evidence considered", a["contradicts"] == 0 or any(
            any(x in (c.get("evidence") or []) for x in [e["eid"] for e in inc if e["stance"] == "contradicts"])
            for c in run.d["synthesis"].get("claims", [])), f"{a['contradicts']} contradicting source(s)"),
        ("Commercial sources", commercial <= len(inc) / 2, f"{commercial} of {len(inc)} look like vendor or blog pages"),
        ("Neutral framing", ([v["ok"] for v in run.d["validator"] if v["check"] == "Neutral wording"] or [True])[-1],
         "final framing passed the leading-wording check (earlier rounds may have been sent back)"),
    ]
    run.d["bias"] = [{"check": c, "ok": ok, "detail": d} for c, ok, d in checks]
    for c, ok, d in checks:
        run.check("bias", c, ok, d, "minor")


def report(run, f):
    srcs = {s["id"]: s for s in run.d["sources"]}
    inc = [e for e in run.d["evidence"] if e.get("included")]
    refs = []
    for e in inc:
        s = srcs[e["source"]]
        refs.append({"eid": e["eid"], "ref": scholar.apa({**s, "year": s.get("year") or e.get("year")}), "url": s["url"],
                     "verified": e["checks"]["quote_on_source"] and (not s.get("doi") or bool((s.get("doi_check") or {}).get("exists")))})
    ev = run.d["evidence"]
    flow = {"identified": len(srcs), "unreadable": sum(1 for e in ev if not e.get("checks")),
            "not relevant": sum(1 for e in ev if e.get("checks") and e.get("relevant") is False),
            "failed a check": sum(1 for e in ev if e.get("checks") and e.get("relevant") and not e.get("included")),
            "included": len(inc), "independent studies": run.d["analysis"].get("studies", len(inc)),
            "abstract only": sum(1 for e in inc if e.get("basis") == "abstract only")}
    run.d["report"] = {"references": refs, "flow": flow, "validator_passed": sum(1 for v in run.d["validator"] if v["ok"]),
                       "validator_flagged": sum(1 for v in run.d["validator"] if not v["ok"]),
                       "fix_rounds": sum(s["rounds"] for s in run.d["stages"])}


# ------------------------------------------------------------------ the loop

def _last(gen):
    ev = None
    for ev in gen:
        pass
    return ev["run"]


def research(question: str, csv_text: str | None = None, replicas: int = 1):
    """Generator: yields {"kind": "status"|"done", "msg", "run"} snapshots as both agents work.

    replicas > 1 = stability check: the whole research is repeated independently (new searches, new readings) and the
    report says how often the verdict came out the same. The first run is always the one shown: no cherry-picking."""
    if "anthropic" not in config.available():
        raise RuntimeError("The research agent needs an Anthropic key (it uses Claude web search and structured citations).")
    config.ENGINE.set("anthropic")
    llm.client()   # build the client here: worker threads can't always read Streamlit secrets
    if replicas <= 1:
        yield from _once(question, csv_text)
        return
    with ThreadPoolExecutor(replicas - 1) as rpool:
        futs = [_submit(rpool, _last, _once(question, csv_text)) for _ in range(replicas - 1)]
        main = None
        for ev in _once(question, csv_text):
            main = ev["run"]
            if ev["kind"] != "done":
                yield ev
        while not all(fu.done() for fu in futs):
            yield {"kind": "status", "msg": f"Stability check: waiting for {sum(not fu.done() for fu in futs)} independent repeat run(s)…", "run": main}
            time.sleep(1)
        others = []
        for fu in futs:
            try:
                others.append(fu.result())
            except Exception as ex:
                others.append({"id": None, "error": f"{type(ex).__name__}: {str(ex)[:120]}"})
    add_stability(main, others)
    (config.RUNS / f"research-{main['id']}.json").write_text(json.dumps(main, indent=1, default=str))
    yield {"kind": "done", "msg": "Done", "run": main}


def add_stability(main: dict, others: list[dict]) -> None:
    """Compare independent repeats with the main run; disagreement lowers certainty. Pure code."""
    def urls(r):
        return {s["url"].lower().rstrip("/") for s in r.get("sources", [])}
    runs = [{"id": main["id"], "verdict": main["synthesis"]["verdict"], "certainty": main["grade"]["label"], "overlap": 1.0}]
    for o in others:
        if not o.get("synthesis"):
            runs.append({"id": o.get("id"), "verdict": None, "error": o.get("error", "did not finish")})
            continue
        u, m = urls(o), urls(main)
        runs.append({"id": o["id"], "verdict": o["synthesis"]["verdict"], "certainty": o["grade"]["label"],
                     "overlap": round(len(u & m) / max(1, len(u | m)), 2)})
    done = [r for r in runs if r["verdict"]]
    same = sum(1 for r in done if r["verdict"] == runs[0]["verdict"])
    st = {"runs": runs, "same_verdict": same, "finished": len(done), "stable": same == len(done) and len(done) > 1}
    main["stability"] = st
    ok = st["stable"]
    detail = (f"{same} of {len(done)} independent runs reached '{runs[0]['verdict']}'"
              + ("" if ok else f" (others: {', '.join(r['verdict'] for r in done[1:])})"))
    main["validator"].append({"stage": "stability", "check": "Same verdict on repeat runs", "ok": ok, "detail": detail,
                              "severity": "ok" if ok else "major", "fix": "" if ok else "certainty downgraded", "t": main.get("secs", 0)})
    g = main["grade"]
    if len(done) > 1 and not ok:
        g["level"] = max(1, g["level"] - 1)
        g["label"] = {4: "High", 3: "Moderate", 2: "Low", 1: "Very low"}[g["level"]]
        g["why"].append(f"verdict changed across {len(done)} independent runs")
    elif ok:
        g["why"].append(f"same verdict in {len(done)} independent runs")
    main["report"]["validator_passed"] = sum(1 for v in main["validator"] if v["ok"])
    main["report"]["validator_flagged"] = sum(1 for v in main["validator"] if not v["ok"])


def _once(question: str, csv_text: str | None = None):
    run = Run(question.strip(), bool(csv_text))
    run.t0 = time.time()
    calls0 = llm.CALLS
    pool, vpool = ThreadPoolExecutor(8), ThreadPoolExecutor(6)
    try:
        yield _snap(run, "Framing the question…")
        fut = _submit(pool, frame, run, question.strip())
        yield from _wait(run, [fut], "Framing: hypotheses, definitions, falsification, search plan… (validator checking)")
        f = fut.result()
        tools = route(run, f, bool(csv_text))
        yield _snap(run, "Tools chosen for this question")
        dfut = _submit(pool, data_test, run, f, csv_text) if csv_text else None   # runs in parallel with the search
        yield from search(run, f, tools, pool)
        yield from read_all(run, f, tools, pool, vpool)
        if sum(1 for e in run.d["evidence"] if e.get("included")) < MIN_USABLE:
            yield _snap(run, "Too little usable evidence: planning a second search round…")
            f2 = refine(run, f)
            if f2:
                yield from search(run, f2, tools, pool)
                yield from read_all(run, f, tools, pool, vpool)
        yield from effect_pass(run, f, pool)
        if "trace" in tools:
            yield from trace_claims(run, f, pool)
        if dfut:
            yield from _wait(run, [dfut], "Finishing the data analysis…")
            dfut.result()
        bfut = _submit(vpool, blind_stance, run, f)
        yield from _wait(run, [bfut], "Validator: a second model re-reads every quote blind…")
        bfut.result()
        split_and_test(run, f)
        pool_effects(run, f)
        yield _snap(run, "Synthesizing from the discovery set…")
        yield from synthesize(run, f, pool, vpool)
        grade(run, f)
        bias_audit(run, f)
        report(run, f)
        run.d["secs"] = round(time.time() - run.t0, 1)
        run.d["model_calls"] = llm.CALLS - calls0   # approximate if several runs share the process
        run.d["done"] = True
        config.RUNS.mkdir(parents=True, exist_ok=True)
        (config.RUNS / f"research-{run.d['id']}.json").write_text(json.dumps(run.d, indent=1, default=str))
        yield {"kind": "done", "msg": "Done", "run": json.loads(json.dumps(run.d, default=str))}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        vpool.shutdown(wait=False, cancel_futures=True)
