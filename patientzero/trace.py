"""The loop: open a page, read it, check the reading, follow the cited link, repeat. Stop rules and verdicts are code."""
from __future__ import annotations

import datetime as dt
import json
import time
import uuid
from urllib.parse import urlparse

from . import config, fetch, llm
from .textcheck import MARKER, context, figure_in_text, norm, quote_on_page

VERDICTS = {
    "original": "Reached the original",
    "changed": "Changed on the way",
    "no_source": "Evidence stops: no source given on page {n}",
    "named_no_link": "Names {named} but gives no link",
    "not_on_page": "The number isn't on the cited page (page {n})",
    "blocked": "Blocked at page {n}",
    "budget": "Not yet at the original: next source {next}",
    "loop": "Loop: page {n} links back to a page already visited",
    "no_citation": "Claude gave no source for this number",
    "error": "Stopped by an error at page {n}",
}
# How each verdict maps to the Trakkr Zombie Stats buckets (used only by the eval).
TRAKKR = {"original": "match", "changed": "changed", "no_citation": "nowhere"}


def _key(u: str) -> str:
    p = urlparse(u)
    return p.netloc.lower().removeprefix("www.") + p.path.rstrip("/").lower() + ("?" + p.query if p.query else "")


def verdict(steps: list[dict], stop: dict) -> dict:
    """Pure function of the steps and the stop reason. Never says "false"; says where the evidence stops."""
    reason = stop["reason"]
    changes = [c for s in steps for c in s.get("changes", [])]
    if reason == "original" and changes:
        reason = "changed"
    label = VERDICTS[reason].format(n=stop.get("step", len(steps)), named=stop.get("named") or "a source",
                                    next=stop.get("next") or "unknown")
    if changes and reason not in ("changed",):
        label += " · and the claim changed on the way"
    if reason in TRAKKR:
        bucket = TRAKKR[reason]
    elif reason in ("no_source", "not_on_page") and stop.get("step", 1) == 1:
        bucket = "nowhere"
    else:
        bucket = "unseen"
    return {"key": reason, "label": label, "bucket": bucket, "changes": len(changes)}


def open_page(url: str, near: str = "", use_cache: bool = False) -> tuple[fetch.Page, list[dict]]:
    """Live fetch, then Anthropic's web fetch, then the web archive. Every attempt is recorded and shown."""
    if use_cache:
        p = fetch.load(url)
        if p and p.ok:
            return p, [{"via": p.via, "ok": True}]
    tries = []
    p = fetch.fetch_live(url)
    tries.append({"via": p.via, "ok": p.ok, "error": p.error, "status": p.status})
    if p.ok:
        fetch.save(p)
        return p, tries
    refused_by_robots = "robots.txt" in p.error
    if not refused_by_robots and config.provider() == "anthropic":
        c = llm.claude_fetch(url)
        tries.append({"via": c.via, "ok": c.ok, "error": c.error})
        if c.ok:
            fetch.save(c)
            return c, tries
    a = fetch.fetch_archived(url, near)
    tries.append({"via": "web archive", "ok": bool(a and a.ok), "error": (a.error if a else "no archive copy")})
    if a and a.ok:
        fetch.save(a)
        return a, tries
    return p, tries


def _new_step(n: int, url: str, reached_by: dict) -> dict:
    return {"n": n, "url": url, "reached_by": reached_by, "page": None, "tries": [], "read": None, "quote": "",
            "context": "", "link_url": None, "named_source": None, "changes": [], "checks": {}}


def trace(claim: dict, start_url: str, *, reached_by: dict | None = None, repeater_quote: str = "",
          trail: dict | None = None, use_cache: bool = False, max_pages: int | None = None,
          budget: float | None = None):
    """Generator. Yields {"kind": "status"|"step"|"done", "msg": str, "trail": trail} as the trail grows."""
    max_pages = max_pages or config.MAX_PAGES
    budget = budget or config.TIME_BUDGET
    t0 = time.time()
    trail = trail or new_trail("citation", claim=claim)
    steps = trail["steps"]
    visited: set[str] = set()
    url, how = start_url, reached_by or {"how": "given"}
    prev_quote, prev_date = repeater_quote, ""
    searches = 0
    stop = None

    while stop is None:
        n = len(steps) + 1
        if _key(url) in visited:
            stop = {"reason": "loop", "step": n - 1}
            break
        if n > max_pages or time.time() - t0 > budget:
            stop = {"reason": "budget", "step": n - 1, "next": url}
            break
        visited.add(_key(url))
        step = _new_step(n, url, how)
        steps.append(step)
        yield {"kind": "status", "msg": f"Page {n}: opening {urlparse(url).netloc}", "trail": trail}

        page, step["tries"] = open_page(url, prev_date, use_cache)
        step["page"] = page.meta()
        if not page.ok:
            stop = {"reason": "blocked", "step": n}
            yield {"kind": "step", "msg": f"Page {n}: could not open ({page.error})", "trail": trail}
            break

        yield {"kind": "status", "msg": f"Page {n}: reading {page.domain()} ({page.via})", "trail": trail}
        try:
            rd = llm.read_page(claim, page)
        except llm.NoKey:
            raise
        except Exception as e:
            step["error"] = f"{type(e).__name__}: {str(e)[:200]}"
            stop = {"reason": "error", "step": n}
            break

        # A page that now redirects elsewhere and lacks the number: read the archive copy from the citing page's time.
        if not rd["found"] and page.redirected and page.via.startswith("live"):
            yield {"kind": "status", "msg": f"Page {n}: redirected and the number is gone; trying the web archive",
                   "trail": trail}
            a = fetch.fetch_archived(url, prev_date)
            step["tries"].append({"via": "web archive (page redirected)", "ok": bool(a and a.ok),
                                  "error": a.error if a else "no archive copy"})
            if a and a.ok:
                rd2 = llm.read_page(claim, a)
                if rd2["found"]:
                    step["redirected_to"] = page.final_url
                    page, rd = a, rd2
                    fetch.save(a)
                    step["page"] = page.meta()

        step["read"] = rd
        step["checks"] = dict(rd["checks"])
        if n == 1 and trail.get("citation") and trail["citation"].get("cited_text"):
            step["checks"]["claude_cited_text_on_page"] = quote_on_page(trail["citation"]["cited_text"], page.text)[0]
        if rd["found"]:
            step["quote"] = MARKER.sub("", rd["reading"]["quote"]).strip()
            step["context"] = context(step["quote"], page.text)
        elif rd["reading"].get("closest_quote") and rd["checks"].get("closest_on_page"):
            step["closest_quote"] = MARKER.sub("", rd["reading"]["closest_quote"]).strip()

        if not rd["found"]:
            stop = {"reason": "not_on_page", "step": n}
            yield {"kind": "step", "msg": f"Page {n}: the number is not on this page", "trail": trail}
            break

        if prev_quote and not (n == 1 and trail.get("mode") == "citation"):  # a typed claim is the user's own words
            try:
                step["changes"] = llm.compare(claim, prev_quote, step["quote"])
            except Exception as e:
                step["changes_error"] = type(e).__name__
        prev_quote, prev_date = step["quote"], page.published or page.archived_on or prev_date

        if rd["original"]:
            stop = {"reason": "original", "step": n}
            yield {"kind": "step", "msg": f"Page {n}: original research (method quoted)", "trail": trail}
            break

        if rd["link"]:
            link = page.links[rd["link"] - 1]
            step["link_url"] = link["url"]
            yield {"kind": "step", "msg": f"Page {n}: cites link [{rd['link']}] → {urlparse(link['url']).netloc}",
                   "trail": trail}
            url, how = link["url"], {"how": "link", "n": rd["link"], "anchor": link["text"], "from": n}
            continue

        named = rd["named_source"]
        step["named_source"] = named
        if named and searches < config.MAX_SEARCHES and time.time() - t0 < budget:
            searches += 1
            yield {"kind": "step", "msg": f"Page {n}: names {named} without a link; searching for it", "trail": trail}
            found = None
            try:
                cands = [u for u in llm.find_named_source(named, claim) if _key(u) not in visited]
            except Exception:
                cands = []
            step["search"] = {"named": named, "candidates": cands}
            for cand in cands[:3]:
                cp, _ = open_page(cand, prev_date, use_cache)
                if cp.ok and figure_in_text(claim["figure"], cp.text)[0] != "absent":
                    found = cand
                    break
            if found:
                url, how = found, {"how": "search", "named": named, "from": n}
                continue
            stop = {"reason": "named_no_link", "step": n, "named": named}
            break
        if named:
            stop = {"reason": "named_no_link", "step": n, "named": named}
            break
        stop = {"reason": "no_source", "step": n}
        yield {"kind": "step", "msg": f"Page {n}: gives no source for the number", "trail": trail}

    trail["stop"] = stop
    trail["verdict"] = verdict(steps, stop)
    trail["secs"] = round(trail.get("secs", 0) + time.time() - t0, 1)
    trail["model_calls"] = llm.CALLS
    save(trail)
    yield {"kind": "done", "msg": trail["verdict"]["label"], "trail": trail}


def new_trail(mode: str, **kw) -> dict:
    t = {"id": dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], "mode": mode,
         "started": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
         "models": config.models(), "steps": [], "stop": None, "verdict": None}
    t.update(kw)
    return t


def check_citation(claim_text: str, url: str, figure: str = "", **kw):
    """Manual mode: a claim and the page that cites it."""
    from .textcheck import first_figure
    claim = {"figure": figure or first_figure(claim_text), "statement": claim_text.strip(), "subject": ""}
    trail = new_trail("citation", claim=claim)
    if not claim["figure"]:
        trail["stop"] = {"reason": "error", "step": 0}
        trail["verdict"] = {"key": "error", "label": "No number found in the claim", "bucket": "unseen", "changes": 0}
        yield {"kind": "done", "msg": trail["verdict"]["label"], "trail": trail}
        return
    yield from trace(claim, url, reached_by={"how": "given"}, repeater_quote=claim["statement"], trail=trail, **kw)


def ask(question: str, **kw):
    """Ask Claude (with web search) the way a user would, then trace the source it cites."""
    trail = new_trail("ask", question=question)
    t0 = time.time()
    yield {"kind": "status", "msg": "Asking Claude (with web search)…", "trail": trail}
    a = llm.ask_claude(question)
    trail.update(answer=a["answer"], citations=a["citations"])
    if not a["citations"]:
        trail["claim"] = {"figure": "", "statement": a["answer"][:300], "subject": ""}
        trail["stop"] = {"reason": "no_citation", "step": 0}
        trail["verdict"] = verdict([], trail["stop"])
        trail["secs"] = round(time.time() - t0, 1)
        save(trail)
        yield {"kind": "done", "msg": trail["verdict"]["label"], "trail": trail}
        return
    yield {"kind": "status", "msg": "Finding the number and the citation behind it…", "trail": trail}
    c = llm.extract_claim(a["answer"], a["citations"])
    if norm(c["statement"]) not in norm(a["answer"]):          # use only words Claude actually wrote
        c["statement"] = c["citation"]["sentence"] if c["citation"] else c["statement"]
    trail["claim"] = {k: c[k] for k in ("figure", "statement", "subject")}
    trail["claim_checks"] = c["checks"]
    trail["citation"] = c["citation"]
    trail["secs"] = round(time.time() - t0, 1)
    if not c["citation"] or not c["figure"]:
        trail["stop"] = {"reason": "no_citation", "step": 0}
        trail["verdict"] = verdict([], trail["stop"])
        save(trail)
        yield {"kind": "done", "msg": trail["verdict"]["label"], "trail": trail}
        return
    yield {"kind": "step", "msg": f"Claude says {c['figure']} and cites {urlparse(c['citation']['url']).netloc}",
           "trail": trail}
    yield from trace(trail["claim"], c["citation"]["url"], reached_by={"how": "cited by Claude"},
                     repeater_quote=c["statement"], trail=trail, **kw)


def save(trail: dict) -> None:
    config.RUNS.mkdir(parents=True, exist_ok=True)
    (config.RUNS / f"{trail['id']}.json").write_text(json.dumps(trail, indent=1, default=str))
