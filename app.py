"""Patient Zero: web app. Run: streamlit run app.py"""
import html
import json
import re
import time
from urllib.parse import urlparse

import streamlit as st

from patientzero import config, trace
from patientzero.textcheck import figure_values

st.set_page_config(page_title="Patient Zero: trace AI-cited statistics", page_icon="🧭", layout="wide")

LIVE_PER_SESSION = 3
LIVE_PER_HOUR = 30

st.markdown("""<style>
.pz-card{border:1px solid rgba(127,127,127,.28);border-radius:12px;padding:14px 16px;margin:6px 0;background:rgba(127,127,127,.05)}
.pz-head{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-weight:600}
.pz-sub{opacity:.7;font-size:.85em;margin:2px 0 8px}
.pz-quote{border-left:3px solid rgba(127,127,127,.5);padding:4px 10px;margin:8px 0;font-size:1.02em}
.pz-ctx{opacity:.65;font-size:.85em}
.pz-chip{display:inline-block;border-radius:999px;padding:1px 9px;margin:2px 4px 2px 0;font-size:.8em;border:1px solid rgba(127,127,127,.3)}
.pz-ok{background:rgba(34,197,94,.16)} .pz-bad{background:rgba(239,68,68,.16)} .pz-info{background:rgba(59,130,246,.14)}
.pz-link{margin:2px 0 2px 22px;padding:4px 0 4px 14px;border-left:3px solid rgba(127,127,127,.45);font-size:.88em;opacity:.85}
.pz-link.search{border-left-style:dashed}
.pz-change{border:1px solid rgba(245,158,11,.6);background:rgba(245,158,11,.10);border-radius:10px;padding:8px 12px;margin:8px 0}
.pz-verdict{border-radius:14px;padding:16px 18px;margin:8px 0 14px;font-size:1.25em;font-weight:700}
.pz-match{background:rgba(34,197,94,.18);border:1px solid rgba(34,197,94,.6)}
.pz-changed{background:rgba(245,158,11,.18);border:1px solid rgba(245,158,11,.7)}
.pz-nowhere{background:rgba(239,68,68,.15);border:1px solid rgba(239,68,68,.6)}
.pz-unseen{background:rgba(127,127,127,.14);border:1px solid rgba(127,127,127,.5)}
mark{background:#fde68a;color:#111;padding:0 2px;border-radius:3px}
</style>""", unsafe_allow_html=True)

E = html.escape


def mark_figure(text: str, figure: str) -> str:
    """Escape page text, then highlight the figure's numbers."""
    out = E(text or "")
    for v in figure_values(figure):
        s = str(int(v)) if v == int(v) else str(v)
        out = re.sub(rf"(?<![\d.,])({re.escape(s)}(?:\.\d+)?\s?%?)(?![\d])", r"<mark>\1</mark>", out)
    return out


def chip(ok, label: str) -> str:
    cls = "pz-info" if ok is None else ("pz-ok" if ok else "pz-bad")
    sym = "" if ok is None else ("✓ " if ok else "✗ ")
    return f'<span class="pz-chip {cls}">{sym}{E(label)}</span>'


CHECK_LABELS = {
    "quote_on_page": "quote is on the page word for word",
    "figure_in_quote": "number matches",
    "link_valid": "cited link exists on the page",
    "method_on_page": "method quote is on the page",
    "closest_on_page": "closest sentence is on the page",
    "claude_cited_text_on_page": "Claude's cited text is on this page",
}


def render_checks(checks: dict) -> str:
    out = []
    for k, label in CHECK_LABELS.items():
        if k not in checks:
            continue
        v = checks[k]
        if k == "figure_in_quote":
            out.append(chip(v != "absent", "number matches" + (" (rounded/words)" if v == "approx" else "")))
        else:
            out.append(chip(bool(v), label))
    return "".join(out)


def how_reached(s: dict) -> str:
    r = s["reached_by"]
    if r.get("how") == "link":
        return f'link [{r.get("n")}] "{r.get("anchor") or "…"}" on page {r.get("from")}'
    if r.get("how") == "search":
        return f'found by searching for {r.get("named")} (named on page {r.get("from")} without a link)'
    if r.get("how") == "cited by Claude":
        return "cited by Claude"
    return "the page you gave"


def render_trail(trail: dict, status: str = ""):
    v = trail.get("verdict")
    claim = trail.get("claim") or {}
    fig = claim.get("figure", "")
    if v:
        st.markdown(f'<div class="pz-verdict pz-{v["bucket"]}">{E(v["label"])}</div>', unsafe_allow_html=True)
    elif status:
        st.info(status, icon="⏳")

    if trail.get("mode") == "ask":
        q = trail.get("question", "")
        body = f'<div class="pz-card"><div class="pz-head"><span>Claude\'s answer</span><span class="pz-sub">{E(trail.get("models", {}).get("ask", ""))} + web search</span></div>'
        body += f'<div class="pz-sub">Q: {E(q)}</div>'
        if trail.get("answer"):
            body += f'<div>{mark_figure(trail["answer"], fig)}</div>'
        c = trail.get("citation")
        if c:
            body += f'<div class="pz-sub" style="margin-top:8px">The number is backed by this citation: <a href="{E(c["url"])}" target="_blank">{E(urlparse(c["url"]).netloc)}</a></div>'
        if trail.get("claim_checks"):
            cc = trail["claim_checks"]
            body += chip(cc.get("figure_in_answer"), "number is in Claude's answer")
            body += chip(cc.get("figure_in_cited_text"), "number is in the text Claude cites")
        body += "</div>"
        st.markdown(body, unsafe_allow_html=True)
    elif claim:
        st.markdown(f'<div class="pz-card"><div class="pz-head"><span>Claim being traced</span><span class="pz-sub">figure: {E(fig)}</span></div>'
                    f'<div>{mark_figure(claim.get("statement", ""), fig)}</div></div>', unsafe_allow_html=True)

    for s in trail.get("steps", []):
        r = s["reached_by"]
        st.markdown(f'<div class="pz-link {"search" if r.get("how") == "search" else ""}">↓ {E(how_reached(s))}</div>',
                    unsafe_allow_html=True)
        pg = s.get("page") or {}
        dom = pg.get("domain") or urlparse(s["url"]).netloc
        title = pg.get("title") or ""
        when = (pg.get("fetched_at") or "")[:16].replace("T", " ")
        via = pg.get("via", "")
        if pg.get("archive_url"):
            via = f'web archive copy from {pg.get("archived_on")}'
        b = f'<div class="pz-card"><div class="pz-head"><span>Page {s["n"]} · {E(dom)}</span><span class="pz-sub">{E(via)} · fetched {E(when)}</span></div>'
        link = pg.get("archive_url") or s["url"]
        b += f'<div class="pz-sub"><a href="{E(link)}" target="_blank">{E(title[:110] or s["url"][:110])}</a>'
        if pg.get("published"):
            b += f' · published {E(pg["published"])}'
        b += "</div>"
        if s.get("redirected_to"):
            b += chip(None, f'live page now redirects to {urlparse(s["redirected_to"]).netloc}, so the archived copy was read')
        fails = [t for t in s.get("tries", []) if not t.get("ok")]
        for t in fails:
            b += chip(False, f'{t.get("via")}: {t.get("error") or "failed"}')
        if s.get("quote"):
            b += f'<div class="pz-quote">“{mark_figure(s["quote"], fig)}”</div>'
        elif pg.get("ok") is False:
            b += f'<div class="pz-quote">Could not open this page: {E(pg.get("error", ""))}</div>'
        elif s.get("read"):
            b += '<div class="pz-quote">This page does not state the number.</div>'
            if s.get("closest_quote"):
                b += f'<div class="pz-ctx">Closest sentence on the page: “{mark_figure(s["closest_quote"], fig)}”</div>'
        b += render_checks(s.get("checks", {}))
        rd = s.get("read") or {}
        if rd.get("retries"):
            b += chip(None, f'model re-asked {len(rd["retries"])}× after a failed check')
        if rd.get("original"):
            b += f'<div class="pz-ctx" style="margin-top:6px">Method on the page: “{E(rd["reading"].get("method_quote", ""))}”</div>'
        if s.get("named_source") and not s.get("link_url"):
            b += f'<div class="pz-ctx" style="margin-top:6px">Credits <b>{E(s["named_source"])}</b> without a link.</div>'
        b += "</div>"
        st.markdown(b, unsafe_allow_html=True)
        for ch in s.get("changes", []):
            prev = "the claim" if s["n"] == 1 else f"page {s['n'] - 1}"
            st.markdown(f'<div class="pz-change"><b>Changed ({E(ch["kind"])}):</b> page {s["n"]} says “{E(ch["source_words"])}”, '
                        f'{E(prev)} says “{E(ch["repeater_words"])}”</div>', unsafe_allow_html=True)
        if s.get("context"):
            with st.expander(f"Page {s['n']}: the quote in context"):
                st.markdown(f'<div class="pz-ctx">{mark_figure(s["context"], fig)}</div>', unsafe_allow_html=True)

    if v:
        st.caption(f'{trail.get("secs", "?")} s · {trail.get("model_calls", "?")} model calls · trail {trail.get("id")} · '
                   f'every quote above was checked against the saved page text by code, not by a model.')
        with st.expander("Raw trail (JSON)"):
            st.json(trail, expanded=False)


@st.cache_resource
def hourly_counter():
    return {"hour": "", "n": 0}


def live_allowed() -> tuple[bool, str]:
    if not config.api_key():
        return False, "Live runs need an ANTHROPIC_API_KEY. Saved trails work without one."
    st.session_state.setdefault("live_runs", 0)
    if st.session_state.live_runs >= LIVE_PER_SESSION:
        return False, f"You've used your {LIVE_PER_SESSION} live runs for this session. Saved trails are still available."
    c, hour = hourly_counter(), time.strftime("%Y%m%d%H")
    if c["hour"] != hour:
        c.update(hour=hour, n=0)
    if c["n"] >= LIVE_PER_HOUR:
        return False, "The hourly limit for live runs on this demo is reached. Try a saved trail, or run it locally."
    return True, ""


def run_live(gen):
    st.session_state.live_runs = st.session_state.get("live_runs", 0) + 1
    hourly_counter()["n"] += 1
    ph = st.empty()
    trail = None
    try:
        for ev in gen:
            trail = ev["trail"]
            with ph.container():
                render_trail(trail, ev["msg"])
    except Exception as e:
        st.error(f"Stopped: {type(e).__name__}: {str(e)[:300]}")
    return trail


def saved_trails() -> dict:
    out = {}
    for d in (config.DEMO, config.RUNS):
        for f in sorted(d.glob("*.json"), reverse=True) if d.exists() else []:
            try:
                t = json.loads(f.read_text())
            except Exception:
                continue
            if not t.get("verdict"):
                continue
            name = t.get("title") or t.get("question") or (t.get("claim") or {}).get("statement", f.stem)
            out[f"{name[:90]}  →  {t['verdict']['label'][:60]}"] = t
    return out


# ------------------------------------------------------------------ page

st.title("🧭 Patient Zero")
st.markdown("**Your AI cites the last page that repeated a number. Patient Zero follows the citations back and shows "
            "exactly where the evidence stops.** Every quote is checked against the page by code; verdicts are facts, "
            "not opinions.")

tabs = st.tabs(["Saved trails", "Ask Claude", "Check a citation", "Evaluation", "How it works"])

with tabs[0]:
    trails = saved_trails()
    if not trails:
        st.info("No saved trails yet.")
    else:
        pick = st.selectbox("Pick a trail (instant, no API calls)", list(trails))
        render_trail(trails[pick])

with tabs[1]:
    st.markdown("Ask a question whose answer is a statistic. Claude answers with web search, the way you'd use it, "
                "and Patient Zero traces the source Claude cites.")
    EX = ["What percentage of mobile site visits are abandoned if a page takes over 3 seconds to load?",
          "What percentage of startups fail?",
          "How much more expensive is it to acquire a new customer than to keep an existing one?",
          "What percentage of salespeople give up after one follow-up?"]
    cols = st.columns(len(EX))
    for i, ex in enumerate(EX):
        if cols[i].button(ex, key=f"ex{i}", use_container_width=True):
            st.session_state.q = ex
    q = st.text_input("Question", key="q", placeholder="e.g. What share of online shopping carts are abandoned?")
    ok, why = live_allowed()
    if not ok:
        st.warning(why)
    if st.button("Trace it live (about 6–12 model calls, ~1 minute)", type="primary", disabled=not ok or not q):
        run_live(trace.ask(q))

with tabs[2]:
    st.markdown("Paste a sentence with a number and the page that states it. Patient Zero checks that page and follows "
                "its source.")
    EXC = [("53% of mobile website visitors will leave if a webpage doesn't load within three seconds",
            "https://www.marketingdive.com/news/google-53-of-mobile-users-abandon-sites-that-take-over-3-seconds-to-load/426070/"),
           ("More than 90% of startups fail",
            "https://startupgenome.com/report/why-startups-fail-premature-scaling/why-startups-fail-premature-scaling")]
    c1, c2 = st.columns(2)
    for i, (cl, u) in enumerate(EXC):
        if (c1 if i == 0 else c2).button(f"Example: {cl[:60]}…", key=f"exc{i}", use_container_width=True):
            st.session_state.claim, st.session_state.url = cl, u
    claim = st.text_area("Claim", key="claim", height=80)
    url = st.text_input("Page that states it (URL)", key="url")
    fig = st.text_input("Figure (optional; detected automatically)", key="fig")
    ok, why = live_allowed()
    if not ok:
        st.warning(why)
    valid = bool(claim and url.startswith(("http://", "https://")))
    if st.button("Trace it live (about 4–10 model calls)", type="primary", disabled=not ok or not valid):
        run_live(trace.check_citation(claim, url, fig))

with tabs[3]:
    f = config.ROOT / "eval" / "results.md"
    st.markdown(f.read_text() if f.exists() else "Evaluation results will appear here.")

with tabs[4]:
    f = config.ROOT / "docs" / "how-it-works.md"
    st.markdown(f.read_text() if f.exists() else "")
