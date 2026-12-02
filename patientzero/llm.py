"""Model calls. Every answer is a forced, schema-shaped tool call, and every claim in it is checked by code
(textcheck) before the harness uses it. A failed check goes back to the model with the exact reason."""
from __future__ import annotations

import base64
import json
import re
import time

import anthropic
import requests

from . import config, fetch
from .textcheck import MARKER, figure_in_text, figure_values, footnotes_for, norm, quote_on_page

_client: anthropic.Anthropic | None = None
_strict_ok = True  # flips to False if the API rejects strict tool schemas
CALLS = 0          # model calls made in this process (shown on each trail)


class NoKey(RuntimeError):
    pass


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        key = config.api_key()
        if not key:
            raise NoKey("No ANTHROPIC_API_KEY (set the environment variable or create a .key file).")
        _client = anthropic.Anthropic(api_key=key, max_retries=3, timeout=120)
    return _client


def _create(**kw):
    global CALLS
    CALLS += 1
    return client().messages.create(**kw)


# ------------------------------------------------------------------ Groq (OpenAI-compatible API)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _groq(payload: dict) -> dict:
    global CALLS
    key = config.groq_key()
    if not key:
        raise NoKey("No GROQ_API_KEY.")
    for attempt in range(5):
        CALLS += 1
        r = requests.post(GROQ_URL, headers={"Authorization": f"Bearer {key}"}, json=payload, timeout=120)
        if r.status_code == 429 or r.status_code >= 500:   # rate limit: wait as told, then retry
            time.sleep(min(float(r.headers.get("retry-after") or 2 ** attempt), 20))
            continue
        if r.status_code == 400 and "tool_use_failed" in r.text and attempt == 0:
            continue                                         # the model produced a malformed call: one more try
        if r.status_code != 200:
            raise RuntimeError(f"Groq HTTP {r.status_code}: {r.text[:300]}")
        return r.json()
    raise RuntimeError("Groq: rate limited, try again in a minute")


def _defaults(schema: dict, args: dict) -> dict:
    """Fill keys a model left out, so a missing field can never crash the harness (it just counts as empty)."""
    for k in schema.get("required", []):
        if k not in args:
            t = schema["properties"][k].get("type")
            t = t[0] if isinstance(t, list) else t
            args[k] = {"boolean": False, "array": [], "string": ""}.get(t)
    return args


def _groq_forced(model: str, system: str, messages: list, tool: dict, max_tokens: int) -> dict:
    payload = {"model": model, "temperature": 0, "max_tokens": max(max_tokens, 4000),
               "messages": [{"role": "system", "content": system}] + messages,
               "tools": [{"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                                            "parameters": tool["input_schema"]}}],
               "tool_choice": {"type": "function", "function": {"name": tool["name"]}}}
    if "gpt-oss" in model:
        payload["reasoning_effort"] = "low"
    msg = _groq(payload)["choices"][0]["message"]
    calls = msg.get("tool_calls") or []
    try:
        args = json.loads(calls[0]["function"]["arguments"]) if calls else {}
    except (json.JSONDecodeError, KeyError):
        args = {}
    return _defaults(tool["input_schema"], args if isinstance(args, dict) else {})


def _urls_in(obj) -> list[tuple[str, str, str]]:
    """(url, title, text) for every search result inside Groq's executed_tools, whatever its exact shape."""
    out = []
    if isinstance(obj, dict):
        if isinstance(obj.get("url"), str) and obj["url"].startswith("http"):
            out.append((obj["url"], str(obj.get("title") or ""), str(obj.get("content") or obj.get("snippet") or "")))
        for v in obj.values():
            out += _urls_in(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _urls_in(v)
    return out


def _lines(content: str, a: int, b: int) -> str:
    """Lines La..Lb of a page Groq's browser opened (its content comes as "L12: text" lines)."""
    got = {int(m.group(1)): m.group(2) for m in re.finditer(r"^L(\d+): ?(.*)$", content or "", re.M)}
    return " ".join(got.get(i, "") for i in range(a, b + 1)).strip()


def _groq_search(prompt: str) -> tuple[str, list[dict]]:
    """gpt-oss on Groq with its built-in browser search. Returns (answer, sources), the sources it opened first."""
    msg = _groq({"model": config.GROQ_ASK_MODEL, "max_tokens": 3000, "reasoning_effort": "low",
                 "tools": [{"type": "browser_search"}], "tool_choice": "required",
                 "messages": [{"role": "user", "content": prompt}]})["choices"][0]["message"]
    raw = msg.get("content") or ""
    marks = [(int(a), int(b or a)) for a, b in re.findall(r"【\d+†L(\d+)(?:-L(\d+))?】", raw)]
    answer = re.sub(r"【[^】]*】", "", raw).strip()          # drop its 【0†L12-L13】 citation markers
    found = _urls_in(msg.get("executed_tools") or [])
    opened = {u: c for u, _, c in found if c.lstrip().startswith("L0:")}
    titles = {u: t for u, t, _ in found}
    in_answer = [u.rstrip(".,;:)") for u in re.findall(r"https?://[^\s)\]>\"']+", answer)]
    order = list(dict.fromkeys(in_answer + list(opened) + [u for u, _, _ in found]))
    cites = []
    for u in order[:8]:
        cited = " ".join(_lines(opened[u], a, b) for a, b in marks) if u in opened and marks else ""
        cites.append({"url": u, "title": titles.get(u, "").split(" - viewing lines")[0], "cited_text": cited[:600],
                      "sentence": answer})
    return answer, cites


# ------------------------------------------------------------------ one forced, schema-shaped call (either provider)

_no_force: set = set()


def _forced(model: str, system: str, messages: list, tool: dict, max_tokens: int = 1500) -> dict:
    """Force one tool call and return its input. Uses strict schemas when the API accepts them."""
    global _strict_ok
    if config.provider() == "groq":
        return _groq_forced(model, system, messages, tool, max_tokens)
    t = dict(tool, strict=True) if _strict_ok else tool
    if model in _no_force:  # some models reject forced tool_choice: ask for the tool in words, then require it
        r = _create(model=model, max_tokens=max_tokens, system=system + f"\n\nAnswer ONLY by calling the {tool['name']} tool.",
                    messages=messages, tools=[t], tool_choice={"type": "auto"})
        b = next((b for b in r.content if b.type == "tool_use"), None)
        if not b:
            raise RuntimeError(f"{model} did not call {tool['name']}")
        return _defaults(tool["input_schema"], dict(b.input))
    try:
        r = _create(model=model, max_tokens=max_tokens, system=system, messages=messages, tools=[t],
                    tool_choice={"type": "tool", "name": tool["name"]})
    except anthropic.BadRequestError as e:
        if "tool_choice" in str(e) and "not supported" in str(e):
            _no_force.add(model)
            return _forced(model, system, messages, tool, max_tokens)
        if not _strict_ok or "strict" not in str(e).lower() and "schema" not in str(e).lower():
            raise
        _strict_ok = False
        r = _create(model=model, max_tokens=max_tokens, system=system, messages=messages, tools=[tool],
                    tool_choice={"type": "tool", "name": tool["name"]})
    return _defaults(tool["input_schema"], dict(next(b for b in r.content if b.type == "tool_use").input))


def _read_model() -> str:
    return config.models()["read"]


# ------------------------------------------------------------------ step 0: ask Claude, the way a user would

def ask_claude(question: str) -> dict:
    """Plain Claude with web search. Returns its answer and its real citations (url, title, cited_text).
    On Groq: gpt-oss with Groq's built-in browser search, and the sources it opened."""
    t = time.time()
    if config.provider() == "groq":
        answer, cites = _groq_search(question.strip() + "\n\nAnswer briefly with the figure and give the URL of your source.")
        return {"answer": answer, "citations": cites, "model": config.GROQ_ASK_MODEL, "secs": round(time.time() - t, 1)}
    messages = [{"role": "user", "content": question.strip() + "\n\nAnswer briefly with the figure and cite your source."}]
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]
    r = _create(model=config.ASK_MODEL, max_tokens=1500, messages=messages, tools=tools)
    for _ in range(2):  # a long server-tool turn can pause; let it continue
        if r.stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": r.content}]
        r = _create(model=config.ASK_MODEL, max_tokens=1500, messages=messages, tools=tools)
    parts, cites = [], []
    for b in r.content:
        if b.type == "text":
            parts.append(b.text)
            for c in b.citations or []:
                if c.type == "web_search_result_location":
                    cites.append({"url": c.url, "title": c.title or "", "cited_text": c.cited_text or "",
                                  "sentence": b.text})
    seen, uniq = set(), []
    for c in cites:
        if c["url"] not in seen:
            seen.add(c["url"])
            uniq.append(c)
    return {"answer": "".join(parts).strip(), "citations": uniq, "model": config.ASK_MODEL,
            "secs": round(time.time() - t, 1)}


CLAIM_TOOL = {
    "name": "record_claim",
    "description": "Record the main statistic in the answer and which citation backs it.",
    "input_schema": {"type": "object", "additionalProperties": False,
                     "required": ["figure", "statement", "subject", "citation"],
                     "properties": {
                         "figure": {"type": "string", "description": "The main figure exactly as written in the answer, e.g. '53%', '$4.99 million', '5 to 25 times'."},
                         "statement": {"type": "string", "description": "The sentence of the answer that states the figure, copied exactly."},
                         "subject": {"type": "string", "description": "What the figure measures, in under 12 words, in the answer's own words."},
                         "citation": {"type": ["integer", "null"], "description": "Number of the citation in the list that backs the figure, or null."}}}}


def extract_claim(answer: str, citations: list[dict]) -> dict:
    """Which statistic did Claude give, and which of its citations backs it? Checked by code afterwards."""
    listed = "\n".join(f"[{i + 1}] {c['url']}\n    cited text: {c['cited_text'][:200]}" for i, c in enumerate(citations))
    c = _forced(_read_model(), "You extract the main statistic from an AI answer. Copy text exactly. Never invent.",
                [{"role": "user", "content": f"Answer:\n{answer}\n\nCitations:\n{listed}"}], CLAIM_TOOL, 600)
    checks = {"figure_in_answer": figure_in_text(c.get("figure", ""), answer)[0] != "absent"}
    idx = c.get("citation")
    valid = isinstance(idx, int) and 1 <= idx <= len(citations)
    if not valid or figure_in_text(c.get("figure", ""), citations[idx - 1]["sentence"])[0] == "absent":
        # fall back to the first citation attached to a sentence that states the figure
        for i, cit in enumerate(citations):
            if figure_in_text(c.get("figure", ""), cit["sentence"])[0] != "absent":
                idx, valid = i + 1, True
                break
    if not valid:
        idx = 1 if citations else None
    checks["citation_backs_figure"] = bool(idx) and figure_in_text(c.get("figure", ""), citations[idx - 1]["sentence"])[0] != "absent"
    cit = citations[idx - 1] if idx else None
    checks["figure_in_cited_text"] = bool(cit) and figure_in_text(c.get("figure", ""), cit["cited_text"])[0] != "absent"
    return {"figure": c.get("figure", ""), "statement": c.get("statement", ""), "subject": c.get("subject", ""),
            "citation_index": idx, "citation": cit, "checks": checks}


# ------------------------------------------------------------------ reading one page

READ_TOOL = {
    "name": "record_page",
    "description": "Record what this page says about the statistic being traced.",
    "input_schema": {"type": "object", "additionalProperties": False,
                     "required": ["figure_found", "quote", "closest_quote", "source_link", "named_source",
                                  "is_original", "method_quote"],
                     "properties": {
                         "figure_found": {"type": "boolean", "description": "Does this page state the statistic's figure?"},
                         "quote": {"type": "string", "description": "The exact sentence from the page that states the figure, copied character for character. Empty if not found."},
                         "closest_quote": {"type": "string", "description": "If the figure is not on the page: the exact sentence that comes closest (e.g. a related number). Otherwise empty."},
                         "source_link": {"type": ["integer", "null"], "description": "n of the link [Ln] that this page gives as the source FOR THIS FIGURE, or null."},
                         "named_source": {"type": ["string", "null"], "description": "Organisation, report or study the page credits for the figure WITHOUT linking it, or null."},
                         "is_original": {"type": "boolean", "description": "True only if the figure is a RESULT of research this page's authors did themselves (their own survey, data, experiment or analysis), and the page says how it was measured. A figure stated as background or in an introduction is NOT original, even inside a research report."},
                         "method_quote": {"type": "string", "description": "If is_original: exact words saying how THIS figure was measured (sample, date or method). Otherwise empty."}}}}

READ_SYSTEM = """You read one web page for a fact-checking harness that traces a statistic back to its original source.
Rules:
- Copy text EXACTLY as it appears on the page. Never paraphrase, correct, shorten or join sentences.
- Links on the page appear as [Ln] right after the linked words (e.g. "research by Google [L9]"); the list of links
  [L1], [L2]... follows the page text. A plain number or [6] printed in the page is the page's OWN footnote marker,
  not one of our links: look up that footnote's text further down the page.
- source_link: the n of the link [Ln] this page gives as the source FOR THIS FIGURE: a link in or right next to the
  figure's sentence, or the link inside the footnote/reference attached to it. Never navigation, related articles,
  ads or share links. If the page gives no link for the figure, use null. Never guess.
- If the figure's footnote credits the publisher's OWN data (e.g. a Google page whose footnote says "Google Data,
  n=3.7K, Global, March 2016"), the page is the original: is_original=true and method_quote = that footnote text.
- An average or analysis the page's authors calculated themselves (e.g. "we calculated the average of 50 studies")
  is their own analysis: is_original=true, method_quote = the words saying how they calculated it.
- named_source: who the page credits for the figure without a link (e.g. "according to Google"), else null.
- is_original: true only if the figure is a result of this page's OWN research and the page says how it was measured.
  A page that cites someone else is not original. A research report that states the figure as background, in its
  introduction, without showing how it measured it, is not original for this figure.
- method_quote: only if is_original, the exact words saying how THIS figure was measured (e.g. "n=3.7K, March 2016").
  A description of the report's other research does not count.
- If the figure is not on the page: figure_found=false, quote="", and closest_quote = the exact closest sentence or "".
- When unsure, say less: null or empty is always allowed. Inventing text or links is never allowed."""


def _excerpt(marked: str, figure: str, limit: int = 60000, head: int = 8000, tail: int = 6000, win: int = 2500,
             hits: int = 6) -> str:
    """The page if it fits; otherwise its start, its end (footnotes live there) and a window around each figure."""
    if len(marked) <= limit:
        return marked
    spans = [(0, head), (len(marked) - tail, len(marked))]
    for v in figure_values(figure)[:3]:
        s = str(int(v)) if v == int(v) else str(v)
        for m in list(re.finditer(rf"(?<![\d.]){re.escape(s)}(?!\d)", marked))[:hits]:
            spans.append((max(0, m.start() - win), min(len(marked), m.end() + win)))
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return "\n[...]\n".join(marked[a:b] for a, b in merged)


def _check_reading(rd: dict, claim: dict, page: fetch.Page) -> tuple[dict, list[str]]:
    """Code checks on the model's reading. Returns (checks, errors to send back to the model)."""
    checks, errs = {}, []
    fig = claim["figure"]
    if rd.get("figure_found"):
        ok, how = quote_on_page(rd.get("quote", ""), page.text)
        checks["quote_on_page"], checks["quote_match"] = ok, how
        if not ok:
            errs.append(f'Your quote is not on the page word for word: "{rd.get("quote", "")[:300]}". '
                        "Copy the sentence exactly as it appears in the page text.")
        else:
            checks["figure_in_quote"] = figure_in_text(fig, rd["quote"])[0]
            if checks["figure_in_quote"] == "absent":
                errs.append(f"Your quote does not contain the figure {fig}. Quote the sentence that states it, "
                            "or set figure_found to false.")
    else:
        if figure_in_text(fig, page.text)[0] == "exact" and not rd.get("_hinted"):
            errs.append(f"The number in {fig} does appear on this page. If one of those sentences states this "
                        "statistic, set figure_found to true and quote it exactly; otherwise keep figure_found false.")
        if rd.get("closest_quote"):
            checks["closest_on_page"] = quote_on_page(rd["closest_quote"], page.text)[0]
    n = rd.get("source_link")
    if n is not None:
        checks["link_valid"] = isinstance(n, int) and 1 <= n <= len(page.links)
        if not checks["link_valid"]:
            errs.append(f"Link L{n} does not exist: this page has links L1 to L{len(page.links)}. "
                        "Use a number from the list, or null.")
    if rd.get("method_quote"):
        checks["method_on_page"] = quote_on_page(rd["method_quote"], page.text)[0]
        if not checks["method_on_page"]:
            errs.append(f'Your method_quote is not on the page word for word: "{rd["method_quote"][:200]}". '
                        "Copy it exactly, or leave it empty.")
    return checks, errs


def read_page(claim: dict, page: fetch.Page) -> dict:
    """Ask the model what the page says about the statistic, check every part, retry once with the exact errors."""
    small = config.provider() == "groq"   # Groq's free tier allows 8k tokens a minute: send a tighter excerpt
    text = _excerpt(page.marked, claim["figure"], 9000, 1500, 1500, 1500, 3) if small else _excerpt(page.marked, claim["figure"])
    shown = page.links
    if small:
        refs = {int(x) for x in re.findall(r"\[L(\d+)\]", text)}
        shown = [l for l in page.links if l["n"] in refs] if refs else page.links[:60]
    links = "\n".join(f"[L{l['n']}] {l['url']}" + (f'  "{l["text"]}"' if l["text"] else "") for l in shown[:400])
    user = (f"Statistic being traced: {claim['figure']}\nAs stated: {claim.get('statement') or claim['figure']}\n"
            f"What it measures: {claim.get('subject', '')}\n\nPage: {page.title or page.domain()} ({page.final_url or page.url})\n"
            f"--- PAGE TEXT (our links marked [Ln]) ---\n{text}\n"
            f"--- NUMBERED LINKS ---\n{links or '(none)'}")
    notes = footnotes_for(claim["figure"], page.text)
    if notes:
        user += "\n--- FOOTNOTES ATTACHED TO SENTENCES WITH THE FIGURE (found by code; they are on the page) ---\n" + \
            "\n".join(f"footnote {k}: {v}" for k, v in notes.items())
    messages = [{"role": "user", "content": user}]
    attempts = []
    t = time.time()
    rd = _forced(_read_model(), READ_SYSTEM, messages, READ_TOOL)
    checks, errs = _check_reading(rd, claim, page)
    for _ in range(config.READ_RETRIES):
        if not errs:
            break
        attempts.append({"reading": dict(rd), "errors": errs})
        retry = messages + [
            {"role": "assistant", "content": "My previous record_page answer: " + json.dumps(rd)},
            {"role": "user", "content": "The harness checked your answer against the page and these checks failed:\n- "
                                        + "\n- ".join(errs) + "\nCall record_page again, fixing them."}]
        rd = _forced(_read_model(), READ_SYSTEM, retry, READ_TOOL)
        rd["_hinted"] = True
        checks, errs = _check_reading(rd, claim, page)
    rd.pop("_hinted", None)
    # What the harness may rely on: only parts that passed the checks.
    found = bool(rd.get("figure_found")) and checks.get("quote_on_page", False) and checks.get("figure_in_quote") != "absent"
    link = rd.get("source_link") if checks.get("link_valid") else None
    return {"reading": rd, "checks": checks, "unresolved": errs, "retries": attempts,
            "found": found, "link": link,
            "named_source": (rd.get("named_source") or None) if found else None,
            "original": bool(found and rd.get("is_original") and checks.get("method_on_page")),
            "secs": round(time.time() - t, 1)}


# ------------------------------------------------------------------ what changed between two pages

CHANGE_TOOL = {
    "name": "record_changes",
    "description": "Record how the statistic changed between the source and the page that repeats it.",
    "input_schema": {"type": "object", "additionalProperties": False, "required": ["changes"],
                     "properties": {"changes": {"type": "array", "items": {
                         "type": "object", "additionalProperties": False, "required": ["kind", "source_words", "repeater_words"],
                         "properties": {
                             "kind": {"type": "string", "enum": ["number", "measure", "population", "year", "place", "certainty"]},
                             "source_words": {"type": "string", "description": "Exact words from the SOURCE quote."},
                             "repeater_words": {"type": "string", "description": "Exact words from the REPEATING page's quote."}}}}}}}

CHANGE_SYSTEM = """Two quotes state a statistic. The SOURCE quote is from the page that the REPEATING page cites.
List every change in meaning from SOURCE to REPEATING: the number; what was measured (e.g. visits vs visitors,
users vs sessions); who was studied (population); the year or date; the place; or certainty (e.g. "likely to" vs "will").
Copy words exactly from each quote. NOT changes: rewording that keeps the meaning; rounding (70.22% -> 70%, "7 in 10"
-> 70%); added or dropped attribution ("research by X found that"); dropped context that doesn't change what the number
means. Only list a change a careful reader would say makes the claim say something different.
Return an empty list if nothing changed."""


def compare(claim: dict, repeater_quote: str, source_quote: str) -> list[dict]:
    """Changes between a source and the page repeating it. Kept only if both sides' words are in their quotes."""
    res = _forced(_read_model(), CHANGE_SYSTEM, [{"role": "user", "content":
                  f"Statistic: {claim['figure']} ({claim.get('subject', '')})\n\nSOURCE quote:\n{source_quote}\n\n"
                  f"REPEATING quote:\n{repeater_quote}"}], CHANGE_TOOL, 800)
    out = []
    for c in res.get("changes") or []:
        s, r = (c.get("source_words") or "").replace("**", ""), (c.get("repeater_words") or "").replace("**", "")
        ns, nr = norm(MARKER.sub("", s)), norm(MARKER.sub("", r))
        # both sides must be real words from the checked quotes, and one must not just contain the other
        if not (ns and nr and ns not in nr and nr not in ns and ns in norm(source_quote)
                and nr in norm(repeater_quote.replace("**", ""))):
            continue
        # a "number" change must be a different number, not rounding or words-vs-digits
        if c.get("kind") == "number" and figure_values(r) and figure_in_text(r, s)[0] != "absent":
            continue
        out.append({"kind": c.get("kind"), "source_words": s, "repeater_words": r})
    if figure_in_text(claim["figure"], source_quote)[0] == "absent" and not any(c["kind"] == "number" for c in out):
        out.append({"kind": "number", "source_words": source_quote[:120], "repeater_words": claim["figure"]})
    return out


# ------------------------------------------------------------------ fallbacks that need the API

def claude_fetch(url: str) -> fetch.Page:
    """Anthropic's own web fetch tool, which identifies itself and follows its own access rules. Text only: no links."""
    t = time.time()
    page = fetch.Page(url=url, final_url=url, via="Claude web fetch", fetched_at=fetch._now())
    try:
        r = _create(model=config.READ_MODEL, max_tokens=200,  # Anthropic only (trace.open_page checks the provider)
                    tools=[{"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 1, "max_content_tokens": 40000}],
                    messages=[{"role": "user", "content": f"Fetch this URL with the web_fetch tool, then reply DONE.\n{url}"}])
    except Exception as e:
        page.error = f"Claude web fetch failed ({type(e).__name__})"
        return page
    for b in r.content:
        if b.type != "web_fetch_tool_result":
            continue
        c = b.content
        if c.type == "web_fetch_tool_result_error":
            page.error = f"Claude web fetch: {c.error_code}"
            break
        src = c.content.source
        parsed = fetch.parse_pdf(base64.b64decode(src.data)) if src.type == "base64" else fetch.parse_plain(src.data)
        for k, v in parsed.items():
            setattr(page, k, v)
        page.title = c.content.title or page.title
        page.status = 200
        page.ok = len(page.text) > 300
        page.error = "" if page.ok else "Claude web fetch returned almost no text"
        break
    else:
        page.error = page.error or "Claude web fetch returned nothing"
    page.secs = round(time.time() - t, 1)
    return page


def find_named_source(named: str, claim: dict) -> list[str]:
    """Search for a source a page names without linking. Returns candidate URLs; the harness then checks each page."""
    q = (f'Find the original publication by {named} that reports this statistic: {claim["figure"]} '
         f'({claim.get("subject", "")}). Reply with the URL of the original source.')
    if config.provider() == "groq":
        return [c["url"] for c in _groq_search(q)[1]][:3]
    r = _create(model=config.ASK_MODEL, max_tokens=800, messages=[{"role": "user", "content": q}],
                tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 2}])
    urls = []
    for b in r.content:
        if b.type == "text":
            for c in b.citations or []:
                if c.type == "web_search_result_location":
                    urls.append(c.url)
            urls += re.findall(r"https?://[^\s)\]>\"']+", b.text)
    return list(dict.fromkeys(u.rstrip(".,;:") for u in urls))[:3]
