"""Patient Zero: web app. Run: streamlit run app.py"""
import difflib
import html
import json
import re
import time
from urllib.parse import urlparse

import streamlit as st

from patientzero import config, trace
from patientzero.textcheck import figure_values

st.set_page_config(page_title="Patient Zero: where did that number come from?", page_icon="◼", layout="wide")

LIVE_PER_SESSION = 3
LIVE_PER_HOUR = 30
REPO = "https://github.com/MalyadriTalentz/patient-zero"
E = html.escape

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
:root{--ink:#161513;--paper:#f3efe6;--rule:#cdc4b1;--muted:#6f695e;--hl:#ffd84d;--red:#b42318;--amber:#b4470c;--green:#1f6f43;--grey:#57534e}
html,body,.stMarkdown,p,li,input,textarea,button,label{font-family:'IBM Plex Sans',system-ui,sans-serif}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"]{visibility:hidden;height:0}
.block-container{max-width:1080px;padding-top:1.6rem;padding-bottom:4rem}
.mono{font-family:'IBM Plex Mono',monospace}
/* masthead */
.pz-top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;border-top:3px solid var(--ink);border-bottom:1px solid var(--ink);padding:7px 0;font:500 .72rem 'IBM Plex Mono',monospace;letter-spacing:.08em;text-transform:uppercase}
.pz-logo{font-weight:600;letter-spacing:.22em}
.pz-h1{font:400 3.1rem/1.04 'Instrument Serif',serif;margin:22px 0 6px;letter-spacing:-.01em;color:var(--ink)}
.pz-h1 em{color:var(--amber)}
.pz-lede{max-width:720px;color:#3b3833;font-size:1.02rem;margin:8px 0 18px}
.pz-facts{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid var(--ink);border-bottom:1px solid var(--rule)}
.pz-facts div{padding:12px 16px 12px 0;border-right:1px solid var(--rule);margin-right:16px}
.pz-facts div:last-child{border-right:none}
.pz-facts b{display:block;font:400 2.5rem/1 'Instrument Serif',serif}
.pz-facts span{font-size:.86rem;color:#3b3833}
.pz-src{font:.7rem 'IBM Plex Mono',monospace;color:var(--muted);margin:6px 0 20px;letter-spacing:.03em}
.pz-src a{color:var(--muted)}
/* tabs */
[data-baseweb="tab-list"]{gap:22px;border-bottom:1px solid var(--ink)}
[data-baseweb="tab"]{font:500 .76rem 'IBM Plex Mono',monospace!important;letter-spacing:.09em;text-transform:uppercase;padding:8px 0!important}
[data-baseweb="tab"] p{font:inherit!important}
/* widgets */
.stButton button,.stTextInput input,.stTextArea textarea,[data-baseweb="select"]>div{border-radius:2px!important}
.stButton button{font:500 .8rem 'IBM Plex Sans',sans-serif;border:1px solid var(--ink);background:transparent;text-align:left;justify-content:flex-start}
.stButton button[kind="primary"]{background:var(--ink);color:var(--paper);border-color:var(--ink);font-family:'IBM Plex Mono',monospace;text-transform:uppercase;letter-spacing:.06em}
.stButton button:hover{border-color:var(--amber);color:var(--amber)}
.stButton button[kind="primary"]:hover{background:var(--amber);color:#fff}
/* trail */
.pz-k{font:600 .68rem 'IBM Plex Mono',monospace;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.pz-verdict{border:1px solid var(--ink);border-left:8px solid var(--c);background:#fbf9f4;padding:16px 20px;margin:14px 0 18px}
.pz-verdict .pz-vt{font:400 2.1rem/1.1 'Instrument Serif',serif;color:var(--c);margin:4px 0 6px}
.pz-vm{font:.74rem 'IBM Plex Mono',monospace;color:var(--muted)}
.v-match{--c:var(--green)} .v-changed{--c:var(--amber)} .v-nowhere{--c:var(--red)} .v-unseen{--c:var(--grey)}
.pz-hop{display:grid;grid-template-columns:70px 1fr;position:relative}
.pz-rail{position:relative}
.pz-rail:after{content:"";position:absolute;left:24px;top:52px;bottom:0;border-left:1.5px solid var(--ink)}
.pz-hop.search .pz-rail:after{border-left-style:dashed}
.pz-hop.last .pz-rail:after{display:none}
.pz-n{font:400 2.5rem/1 'Instrument Serif',serif;color:var(--ink);padding-top:2px}
.pz-body{padding:0 0 26px;min-width:0}
.pz-arrive{font:600 .68rem 'IBM Plex Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--amber);margin:4px 0 3px}
.pz-dom{font:600 1.05rem 'IBM Plex Mono',monospace;word-break:break-all}
.pz-title{font-size:.88rem;color:#3b3833!important;text-decoration:underline;text-decoration-color:var(--rule)}
.pz-meta{font:.7rem 'IBM Plex Mono',monospace;color:var(--muted);margin:3px 0 0;letter-spacing:.02em}
.pz-q{font:400 1.32rem/1.35 'Instrument Serif',serif;margin:12px 0 10px;padding:0 0 0 14px;border-left:3px solid var(--ink);color:var(--ink)}
.pz-q.none{font:italic .95rem 'IBM Plex Sans',sans-serif;color:var(--muted);border-left-color:var(--rule)}
mark{background:linear-gradient(transparent 52%,var(--hl) 52%);color:inherit;padding:0 1px}
.pz-stamps{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
.st{font:600 .64rem 'IBM Plex Mono',monospace;letter-spacing:.07em;text-transform:uppercase;border:1px solid currentColor;padding:2px 6px}
.st.ok{color:var(--green)} .st.bad{color:var(--red)} .st.info{color:var(--grey)}
.pz-note{font-size:.86rem;color:#3b3833;margin:6px 0}
details.pz-ctx{margin:6px 0;font-size:.84rem;color:#3b3833}
details.pz-ctx summary{font:600 .66rem 'IBM Plex Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);cursor:pointer}
details.pz-ctx p{margin:6px 0 0;padding:8px 10px;background:#fbf9f4;border:1px solid var(--rule)}
.pz-change{border:1px solid var(--amber);margin:12px 0 4px;background:#fdf6ec}
.pz-change .pz-k{color:var(--amber);padding:6px 10px;border-bottom:1px solid var(--amber)}
.pz-cmp{display:grid;grid-template-columns:1fr 1fr}
.pz-cmp div{padding:8px 10px;font:400 1.05rem/1.3 'Instrument Serif',serif}
.pz-cmp div+div{border-left:1px solid var(--amber)}
.pz-cmp span{display:block;font:600 .62rem 'IBM Plex Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin-bottom:3px}
.pz-ans{white-space:pre-wrap;font-size:.92rem;line-height:1.5;margin:8px 0;padding:10px 12px;background:#fbf9f4;border:1px solid var(--rule)}
.pz-askq{font:400 1.35rem/1.3 'Instrument Serif',serif;margin:4px 0}
.pz-end{font:400 1.45rem/1.2 'Instrument Serif',serif;color:var(--c)}
.pz-running{font:.78rem 'IBM Plex Mono',monospace;color:var(--amber);margin:4px 0 0 70px;display:flex;gap:8px;align-items:center}
.pz-dot{width:8px;height:8px;background:var(--amber);display:inline-block;animation:pz 1s infinite}
@keyframes pz{50%{opacity:.15}}
.pz-foot{margin-top:40px;border-top:1px solid var(--ink);padding-top:8px;font:.7rem 'IBM Plex Mono',monospace;color:var(--muted);letter-spacing:.03em}
.pz-foot a{color:var(--muted)}
.stMarkdown table{border-collapse:collapse;font-size:.86rem}
.stMarkdown th{font:600 .68rem 'IBM Plex Mono',monospace;letter-spacing:.06em;text-transform:uppercase;border-bottom:1.5px solid var(--ink)!important;background:transparent!important}
.stMarkdown td,.stMarkdown th{border:none!important;border-bottom:1px solid var(--rule)!important;padding:5px 10px 5px 0!important}

/* evidence map */
.pz-map{margin:6px 0 18px;border-top:1px solid var(--rule);border-bottom:1px solid var(--rule);padding:6px 0;overflow-x:auto}
.pz-map svg{display:block;min-width:520px}
.pz-map .edge{fill:none;stroke:var(--ink);stroke-width:1.6;stroke-dasharray:var(--len);stroke-dashoffset:var(--len);animation:draw .7s ease forwards}
.pz-map .edge.dash{stroke-dasharray:5 5;stroke-dashoffset:0;animation:fade .6s ease both}
.pz-map .node{transform-box:fill-box;transform-origin:center;animation:pop .45s cubic-bezier(.2,1.6,.4,1) both;cursor:pointer}
.pz-map .node:hover circle,.pz-map .node:hover rect{stroke-width:3.5}
.pz-map text{font-family:'IBM Plex Mono',monospace}
.pz-map .lbl{font-size:11px;fill:var(--ink)} .pz-map .sub{font-size:9.5px;fill:var(--muted);letter-spacing:.06em}
.pz-map .elbl{font-size:9.5px;fill:var(--amber);font-weight:600}
@keyframes draw{to{stroke-dashoffset:0}} @keyframes pop{from{transform:scale(0);opacity:0}to{transform:scale(1);opacity:1}}
@keyframes fade{from{opacity:0}to{opacity:1}}
/* replay animation */
.anim .pz-hop{animation:rise .55s ease both}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
/* word diff */
.pz-diff{margin:10px 0 2px;border:1px dashed var(--amber);padding:8px 10px;background:#fffaf1}
.pz-diff .row{font:400 1.06rem/1.5 'Instrument Serif',serif;margin:2px 0}
.pz-diff .row span.tag{display:inline-block;width:118px;font:600 .6rem 'IBM Plex Mono',monospace;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.pz-diff del{color:var(--red);text-decoration:line-through;text-decoration-thickness:2px;background:rgba(180,35,24,.08)}
.pz-diff ins{text-decoration:none;background:rgba(180,71,12,.16);color:var(--amber);font-weight:600;padding:0 2px}
/* hero telephone */
.pz-tel{display:grid;grid-template-columns:1fr 34px 1fr 34px 1fr 34px .8fr;align-items:stretch;margin:4px 0 6px}
.pz-tel .card{border:1px solid var(--ink);background:#fbf9f4;padding:10px 12px;animation:rise .6s ease both}
.pz-tel .card.gone{border-style:dashed;border-color:var(--red);color:var(--red)}
.pz-tel .yr{font:600 .62rem 'IBM Plex Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
.pz-tel .who{font:600 .82rem 'IBM Plex Mono',monospace;margin:2px 0 6px}
.pz-tel .say{font:400 1.08rem/1.3 'Instrument Serif',serif}
.pz-tel .say b{background:linear-gradient(transparent 52%,var(--hl) 52%);font-weight:400}
.pz-tel .arr{display:flex;align-items:center;justify-content:center;font:1.2rem 'IBM Plex Mono',monospace;color:var(--amber);animation:fade .6s ease both}
@media (max-width:700px){.pz-tel{grid-template-columns:1fr}.pz-tel .arr{transform:rotate(90deg)}}
@media (max-width:700px){.pz-h1{font-size:2.2rem}.pz-facts{grid-template-columns:1fr}.pz-facts div{border-right:none}.pz-hop{grid-template-columns:44px 1fr}.pz-n{font-size:1.8rem}.pz-cmp{grid-template-columns:1fr}.pz-running{margin-left:44px}}
</style>""", unsafe_allow_html=True)


def mark_figure(text: str, figure: str) -> str:
    """Escape page text, then highlight the figure's numbers."""
    out = E((text or "").replace("**", ""))
    for v in figure_values(figure):
        s = str(int(v)) if v == int(v) else str(v)
        out = re.sub(rf"(?<![\d.,])({re.escape(s)}(?:\.\d+)?\s?%?)(?![\d])", r"<mark>\1</mark>", out)
    return out


def stamp(ok, label: str) -> str:
    cls = "info" if ok is None else ("ok" if ok else "bad")
    sym = "" if ok is None else ("✓ " if ok else "✗ ")
    return f'<span class="st {cls}">{sym}{E(label)}</span>'


CHECK_LABELS = {
    "quote_on_page": ("Quote is on the page", "Quote NOT on the page"),
    "figure_in_quote": ("Number matches", "Number doesn't match"),
    "link_valid": ("Cited link exists", "Cited link doesn't exist"),
    "method_on_page": ("Method quote on the page", "Method quote NOT on the page"),
    "closest_on_page": ("Closest sentence on the page", "Closest sentence NOT on the page"),
    "claude_cited_text_on_page": ("AI's cited text is on this page", "AI's cited text NOT on this page"),
}


def stamps_for(checks: dict) -> str:
    out = []
    for k, (yes, no) in CHECK_LABELS.items():
        if k in checks:
            v = checks[k]
            ok = (v != "absent") if k == "figure_in_quote" else bool(v)
            lbl = yes + (" (rounded)" if v == "approx" else "") if ok else no
            out.append(stamp(ok, lbl))
    return "".join(out)


def arrival(s: dict) -> str:
    r = s["reached_by"]
    if r.get("how") == "link":
        return f'↳ followed link L{r.get("n")} “{E((r.get("anchor") or "…")[:60])}” on page {r.get("from"):02d}'
    if r.get("how") == "search":
        return f'⌕ found by searching for “{E(r.get("named") or "")}”, named on page {r.get("from"):02d} without a link'
    if r.get("how") == "cited by Claude":
        return "↳ the page the AI cited"
    return "↳ the page you gave"


def word_diff(source: str, repeater: str) -> tuple[str, str]:
    """Word-level diff computed by code (difflib): words dropped from the source, words the repeater added."""
    a, b = (source or "").replace("**", "").split(), (repeater or "").replace("**", "").split()
    key = lambda w: re.sub(r"[^\w%$.]", "", w.lower())
    sm = difflib.SequenceMatcher(None, [key(w) for w in a], [key(w) for w in b], autojunk=False)
    sa, sb = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        ta, tb = E(" ".join(a[i1:i2])), E(" ".join(b[j1:j2]))
        if op == "equal":
            sa.append(ta), sb.append(tb)
        else:
            if ta:
                sa.append(f"<del>{ta}</del>")
            if tb:
                sb.append(f"<ins>{tb}</ins>")
    return " ".join(sa), " ".join(sb)


def node_state(s: dict) -> str:
    pg = s.get("page") or {}
    rd = s.get("read") or {}
    if pg.get("ok") is False or s.get("error"):
        return "blocked"
    if rd.get("original"):
        return "original"
    if s.get("changes"):
        return "changed"
    if not s.get("quote"):
        return "missing"
    return "ok"


COL = {"ok": "#161513", "original": "#1f6f43", "changed": "#b4470c", "missing": "#b42318", "blocked": "#b42318",
       "start": "#f3efe6"}


def map_svg(trail: dict) -> str:
    """The evidence chain as an animated SVG: one node per page, edges labelled with the link followed."""
    steps = trail.get("steps", [])
    v = trail.get("verdict")
    n = len(steps) + 1 + (1 if v else 0)
    gap = 170
    W, H, y = max(gap * n, 560), 150, 62
    xs = [60 + i * gap for i in range(n)]
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="{H}" xmlns="http://www.w3.org/2000/svg">']
    for i in range(1, n):
        x1, x2 = xs[i - 1] + 20, xs[i] - 20
        L = x2 - x1
        dash = i - 1 < len(steps) and steps[i - 1]["reached_by"].get("how") == "search"
        parts.append(f'<path class="edge{" dash" if dash else ""}" style="--len:{L};animation-delay:{.15 + i * .28:.2f}s" '
                     f'd="M{x1} {y} L{x2} {y}"/>')
        if i - 1 < len(steps):
            r = steps[i - 1]["reached_by"]
            lab = {"link": f'link L{r.get("n")}', "search": "search", "cited by Claude": "AI cites"}.get(r.get("how"), "given")
            parts.append(f'<text class="elbl" x="{(x1 + x2) / 2}" y="{y - 10}" text-anchor="middle" '
                         f'style="animation:fade .4s both;animation-delay:{.3 + i * .28:.2f}s">{E(lab)}</text>')
    # node 00
    lbl0 = "AI answer" if trail.get("mode") == "ask" else "the claim"
    parts.append(f'<g class="node" style="animation-delay:.05s"><title>{E((trail.get("claim") or {}).get("statement", "")[:200])}</title>'
                 f'<rect x="{xs[0] - 17}" y="{y - 17}" width="34" height="34" fill="#f3efe6" stroke="#161513" stroke-width="2"/>'
                 f'<text x="{xs[0]}" y="{y + 4}" text-anchor="middle" class="lbl">00</text></g>'
                 f'<text x="{xs[0]}" y="{y + 38}" text-anchor="middle" class="lbl">{E(lbl0)}</text>'
                 f'<text x="{xs[0]}" y="{y + 52}" text-anchor="middle" class="sub">{E((trail.get("claim") or {}).get("figure", "")[:18])}</text>')
    for i, s in enumerate(steps, start=1):
        x, stt = xs[i], node_state(s)
        pg = s.get("page") or {}
        dom = (pg.get("domain") or urlparse(s["url"]).netloc).removeprefix("www.")
        sub = {"ok": "quote checked", "original": "original ✓", "changed": "changed", "missing": "number absent",
               "blocked": "blocked"}[stt]
        if pg.get("archive_url"):
            sub += " · archive"
        fill = COL[stt] if stt in ("ok", "original", "changed") else "#f3efe6"
        tip = s.get("quote") or (pg.get("error") or "number not on this page")
        mark = '<text x="{0}" y="{1}" text-anchor="middle" class="lbl" fill="#b42318" style="font-size:16px;font-weight:700">✗</text>'.format(x, y + 6) \
            if stt in ("missing", "blocked") else f'<text x="{x}" y="{y + 4}" text-anchor="middle" class="lbl" style="fill:#f3efe6">{s["n"]:02d}</text>'
        parts.append(f'<a href="#hop-{s["n"]}"><g class="node" style="animation-delay:{.25 + i * .28:.2f}s"><title>{E(dom)}: {E(tip[:220])}</title>'
                     f'<circle cx="{x}" cy="{y}" r="18" fill="{fill}" stroke="{COL[stt]}" stroke-width="2"/>{mark}</g></a>'
                     f'<text x="{x}" y="{y + 38}" text-anchor="middle" class="lbl">{E(dom[:22])}</text>'
                     f'<text x="{x}" y="{y + 52}" text-anchor="middle" class="sub">{E(sub)}</text>')
    if v:
        x = xs[-1]
        c = {"match": "#1f6f43", "changed": "#b4470c", "nowhere": "#b42318", "unseen": "#57534e"}[v["bucket"]]
        short = {"original": "ORIGINAL", "changed": "CHANGED", "no_source": "NO SOURCE", "named_no_link": "NO LINK",
                 "not_on_page": "NOT ON PAGE", "blocked": "BLOCKED", "budget": "NOT YET", "loop": "LOOP",
                 "no_citation": "NO SOURCE", "error": "ERROR"}.get(v["key"], "END")
        parts.append(f'<g class="node" style="animation-delay:{.25 + (n - 1) * .28:.2f}s"><title>{E(v["label"])}</title>'
                     f'<rect x="{x - 16}" y="{y - 16}" width="32" height="32" fill="{c}"/></g>'
                     f'<text x="{x}" y="{y + 38}" text-anchor="middle" class="lbl" style="fill:{c};font-weight:600">{short}</text>'
                     f'<text x="{x}" y="{y + 52}" text-anchor="middle" class="sub">evidence stops</text>')
    parts.append("</svg>")
    return f'<div class="pz-map">{"".join(parts)}</div>'


def fmt_time(iso: str) -> str:
    return (iso or "")[:16].replace("T", " ")


def trail_html(trail: dict, status: str = "", animate: bool = False) -> str:
    v = trail.get("verdict")
    claim = trail.get("claim") or {}
    fig = claim.get("figure", "")
    steps = trail.get("steps", [])
    h = []
    if v:
        models = trail.get("models", {})
        n_ch = sum(len(s.get("changes", [])) for s in steps)
        h.append(f'<div class="pz-verdict v-{v["bucket"]}"><div class="pz-k">Verdict · decided by code from checked steps only</div>'
                 f'<div class="pz-vt">{E(v["label"])}</div>'
                 f'<div class="pz-vm">{len(steps)} page{"s" * (len(steps) != 1)} · {n_ch} change{"s" * (n_ch != 1)} found · '
                 f'{trail.get("secs", "?")} s · {trail.get("model_calls", "?")} model calls · reader {E(models.get("read", ""))}</div></div>')
    if steps:
        h.append(map_svg(trail))

    # 00: what is being traced
    last_idx = len(steps)
    h.append(f'<div class="pz-hop{" last" if not steps and v else ""}"><div class="pz-rail"><div class="pz-n">00</div></div><div class="pz-body">')
    if trail.get("mode") == "ask":
        h.append(f'<div class="pz-arrive">The question · answered by {E(trail.get("models", {}).get("ask", ""))} with web search</div>')
        h.append(f'<div class="pz-askq">{E(trail.get("question", ""))}</div>')
        ans = trail.get("answer", "")
        if ans:
            short = ans if len(ans) < 900 else ans[:900] + " …"
            h.append(f'<div class="pz-ans">{mark_figure(short, fig)}</div>')
        c = trail.get("citation")
        cc = trail.get("claim_checks") or {}
        if fig:
            h.append(f'<div class="pz-note">The number being traced: <b>{E(fig)}</b>'
                     + (f' · backed by its citation to <span class="mono">{E(urlparse(c["url"]).netloc)}</span>' if c else "") + "</div>")
        if cc:
            h.append('<div class="pz-stamps">' + stamp(cc.get("figure_in_answer"), "Number is in the answer")
                     + stamp(cc.get("figure_in_cited_text"), "Number is in the cited snippet") + "</div>")
    else:
        h.append('<div class="pz-arrive">The claim being traced</div>')
        h.append(f'<div class="pz-q">{mark_figure(claim.get("statement", ""), fig)}</div>')
    h.append("</div></div>")

    for i, s in enumerate(steps):
        pg = s.get("page") or {}
        r = s["reached_by"]
        cls = " search" if r.get("how") == "search" else ""
        if v and i == last_idx - 1:
            cls += " last"
        dom = pg.get("domain") or urlparse(s["url"]).netloc
        via = pg.get("via", "")
        if pg.get("archive_url"):
            via = f'web archive copy of {pg.get("archived_on")}'
        meta = [via.upper(), f'fetched {fmt_time(pg.get("fetched_at"))}']
        if pg.get("published"):
            meta.append(f'published {pg["published"]}')
        link = pg.get("archive_url") or s["url"]
        h.append(f'<div class="pz-hop{cls}" id="hop-{s["n"]}" style="animation-delay:{.15 + i * .18:.2f}s">'
                 f'<div class="pz-rail"><div class="pz-n">{s["n"]:02d}</div></div><div class="pz-body">')
        h.append(f'<div class="pz-arrive">{arrival(s)}</div><div class="pz-dom">{E(dom)}</div>')
        h.append(f'<a class="pz-title" href="{E(link)}" target="_blank" rel="noopener">{E((pg.get("title") or s["url"])[:120])}</a>')
        h.append(f'<div class="pz-meta">{" · ".join(E(m) for m in meta)}</div>')
        fails = [t for t in s.get("tries", []) if not t.get("ok")]
        extra = "".join(stamp(False, f'{t.get("via")}: {t.get("error") or "failed"}'[:80]) for t in fails)
        if s.get("redirected_to"):
            extra += stamp(None, f'live page now redirects to {urlparse(s["redirected_to"]).netloc}: read the archived copy')
        if extra:
            h.append(f'<div class="pz-stamps">{extra}</div>')
        if s.get("quote"):
            h.append(f'<div class="pz-q">“{mark_figure(s["quote"], fig)}”</div>')
        elif pg.get("ok") is False:
            h.append(f'<div class="pz-q none">Could not open this page: {E(pg.get("error", ""))}</div>')
        elif s.get("read"):
            h.append('<div class="pz-q none">This page does not state the number.</div>')
            if s.get("closest_quote"):
                h.append(f'<div class="pz-note">Closest sentence on the page: “{mark_figure(s["closest_quote"], fig)}”</div>')
        h.append(f'<div class="pz-stamps">{stamps_for(s.get("checks", {}))}')
        rd = s.get("read") or {}
        if rd.get("retries"):
            h.append(stamp(None, f're-asked {len(rd["retries"])}× after a failed check'))
        h.append("</div>")
        if rd.get("original"):
            h.append(f'<div class="pz-note"><span class="pz-k">How it was measured</span><br>“{E(rd["reading"].get("method_quote", ""))}”</div>')
        if s.get("named_source") and not s.get("link_url"):
            h.append(f'<div class="pz-note">Credits <b>{E(s["named_source"])}</b> but gives no link.</div>')
        if s.get("error"):
            h.append(f'<div class="pz-note">Error: {E(s["error"])}</div>')
        for ch in s.get("changes", []):
            prev = ("The AI's answer" if trail.get("mode") == "ask" else "The claim") if s["n"] == 1 else f'Page {s["n"] - 1:02d}'
            h.append(f'<div class="pz-change"><div class="pz-k">What changed · {E(ch["kind"])}</div><div class="pz-cmp">'
                     f'<div><span>This page says</span>“{E(ch["source_words"])}”</div>'
                     f'<div><span>{E(prev)} turned it into</span>“{E(ch["repeater_words"])}”</div></div></div>')
        if s.get("changes"):
            prev_q = (steps[i - 1].get("quote") if i else claim.get("statement")) or ""
            da, db = word_diff(s.get("quote", ""), prev_q)
            who = f'page {s["n"] - 1:02d}' if i else ("the AI" if trail.get("mode") == "ask" else "the claim")
            h.append(f'<div class="pz-diff"><div class="pz-k" style="color:var(--amber)">Word by word (computed by code)</div>'
                     f'<div class="row"><span class="tag">This page</span>{da}</div>'
                     f'<div class="row"><span class="tag">Retold by {E(who)}</span>{db}</div></div>')
        if s.get("context"):
            h.append(f'<details class="pz-ctx"><summary>The quote in context</summary><p>{mark_figure(s["context"], fig)}</p></details>')
        h.append("</div></div>")

    if v:
        h.append(f'<div class="pz-hop last v-{v["bucket"]}"><div class="pz-rail"><div class="pz-n">■</div></div><div class="pz-body">'
                 f'<div class="pz-k">End of trail</div><div class="pz-end">{E(v["label"])}</div></div></div>')
    elif status:
        h.append(f'<div class="pz-running"><span class="pz-dot"></span>{E(status)}</div>')
    return f'<div class="{"anim" if animate else ""}">' + "".join(h) + "</div>"


def render_trail(trail: dict, status: str = ""):
    st.markdown(trail_html(trail, status, animate=True), unsafe_allow_html=True)
    if trail.get("verdict"):
        with st.expander("Raw trail as JSON: every check, retry and failed fetch"):
            st.json(trail, expanded=False)


@st.cache_resource
def hourly_counter():
    return {"hour": "", "n": 0}


def live_allowed() -> tuple[bool, str]:
    if config.provider() == "none":
        return False, "Live runs need an API key on the server. The case files work without one."
    st.session_state.setdefault("live_runs", 0)
    if st.session_state.live_runs >= LIVE_PER_SESSION:
        return False, f"You've used your {LIVE_PER_SESSION} live runs for this session. The case files are still open."
    c, hour = hourly_counter(), time.strftime("%Y%m%d%H")
    if c["hour"] != hour:
        c.update(hour=hour, n=0)
    if c["n"] >= LIVE_PER_HOUR:
        return False, "This demo's hourly limit for live runs is reached. Open a case file, or run it locally."
    return True, ""


def run_live(gen):
    st.session_state.live_runs = st.session_state.get("live_runs", 0) + 1
    hourly_counter()["n"] += 1
    ph = st.empty()
    trail = None
    try:
        for ev in gen:
            trail = ev["trail"]
            ph.markdown(trail_html(trail, ev["msg"]), unsafe_allow_html=True)
    except Exception as e:
        st.error(f"Stopped: {type(e).__name__}: {str(e)[:300]}")
        return trail
    if trail:
        ph.empty()
        render_trail(trail)
    return trail


def saved_trails() -> dict:
    out = {}
    for d in (config.DEMO, config.RUNS):
        for f in sorted(d.glob("*.json")) if d.exists() else []:
            try:
                t = json.loads(f.read_text())
            except Exception:
                continue
            if not t.get("verdict") or not t.get("steps"):
                continue
            name = t.get("title") or t.get("question") or (t.get("claim") or {}).get("statement", f.stem)
            out.setdefault(f"{name[:80]}  —  {t['verdict']['label'].split(' · ')[0]}", t)
    return out


BUCKET_COL = {"match": "#1f6f43", "changed": "#b4470c", "unseen": "#8a8478", "nowhere": "#b42318"}
BUCKET_TXT = {"match": "reached a study saying the same", "changed": "study says something different",
              "unseen": "stops at a source nobody can check", "nowhere": "leads nowhere"}


def _alt_theme(ch):
    return ch.configure(background="transparent", font="IBM Plex Mono").configure_view(stroke=None) \
        .configure_axis(labelColor="#161513", titleColor="#6f695e", gridColor="#ddd5c4", domainColor="#161513",
                        labelFontSize=11, titleFontSize=10).configure_legend(labelFontSize=11, titleFontSize=10)


def eval_tab():
    import altair as alt
    import pandas as pd
    f = config.ROOT / "eval" / "summary.json"
    if not f.exists():
        st.markdown("Evaluation results will appear here.")
        return
    s = json.loads(f.read_text())
    st.markdown(f"""<div class="pz-facts" style="grid-template-columns:repeat(4,1fr);margin-top:8px">
<div><b>{s['hc_ok']}/{s['hc_n']}</b><span>hand-checked trails where our verdict matches a human's</span></div>
<div><b>{s['tk_ok']}/{s['tk_n']}</b><span>statistics where we land in the same bucket as Trakkr's researchers</span></div>
<div><b>{s['ct_ok']}/{s['ct_n']}</b><span>AI answers whose cited snippet is word for word on the cited page</span></div>
<div><b>{s['failed_first']}</b><span>model readings that failed a code check and were sent back with the exact error</span></div>
</div><div class="pz-src">Models: {E(str((s.get('models') or {}).get('ask')))} answers, {E(str((s.get('models') or {}).get('read')))} reads pages. Hover the charts for details.</div>""",
                unsafe_allow_html=True)

    c1, c2 = st.columns([1.25, 1])
    with c1:
        st.markdown('<div class="pz-k">Where 29 AI-cited statistics end up: us vs. Trakkr\'s researchers</div>', unsafe_allow_html=True)
        rows = []
        for who, d in (("Patient Zero", s["tk_ours"]), ("Trakkr (hand-checked)", s["tk_theirs"])):
            for bkt in ("match", "changed", "unseen", "nowhere"):
                rows.append({"who": who, "bucket": bkt, "n": d.get(bkt, 0), "meaning": BUCKET_TXT[bkt], "order": list(BUCKET_COL).index(bkt)})
        df = pd.DataFrame(rows)
        ch = alt.Chart(df).mark_bar(height=34).encode(
            x=alt.X("n:Q", stack="normalize", title=None, axis=alt.Axis(format="%", tickCount=4)),
            y=alt.Y("who:N", title=None, sort=["Patient Zero", "Trakkr (hand-checked)"]),
            color=alt.Color("bucket:N", scale=alt.Scale(domain=list(BUCKET_COL), range=list(BUCKET_COL.values())),
                            legend=alt.Legend(orient="bottom", title=None)),
            order=alt.Order("order:Q"),
            tooltip=[alt.Tooltip("who:N", title="who"), alt.Tooltip("bucket:N"), alt.Tooltip("meaning:N"), alt.Tooltip("n:Q", title="statistics")]
        ).properties(height=150)
        st.altair_chart(_alt_theme(ch), width="stretch")
    with c2:
        st.markdown('<div class="pz-k">Agreement, statistic by statistic</div>', unsafe_allow_html=True)
        cells = {(c["trakkr"], c["ours"]): c["n"] for c in s["tk_conf"]}
        order = list(BUCKET_COL)
        dm = pd.DataFrame([{"Trakkr": a, "Patient Zero": o, "n": cells.get((a, o), 0), "agree": a == o} for a in order for o in order])
        base = alt.Chart(dm).encode(x=alt.X("Trakkr:N", sort=order, axis=alt.Axis(orient="top", labelAngle=0)),
                                    y=alt.Y("Patient Zero:N", sort=order))
        rect = base.mark_rect(stroke="#f3efe6", strokeWidth=2).encode(
            color=alt.condition("datum.n == 0", alt.value("#ece6d9"),
                                alt.Color("agree:N", scale=alt.Scale(domain=[True, False], range=["#1f6f43", "#c9a27a"]), legend=None)),
            opacity=alt.condition("datum.n == 0", alt.value(1), alt.Opacity("n:Q", scale=alt.Scale(range=[.45, 1]), legend=None)),
            tooltip=["Trakkr:N", "Patient Zero:N", "n:Q"])
        txt = base.mark_text(fontSize=14, font="IBM Plex Mono").encode(
            text=alt.condition("datum.n > 0", "n:Q", alt.value("")), color=alt.value("#fff"))
        st.altair_chart(_alt_theme((rect + txt).properties(height=200)), width="stretch")

    st.markdown('<div class="pz-k" style="margin-top:14px">Bias test: identical pages that differ only in the group named</div>',
                unsafe_allow_html=True)
    br = s.get("bias_rows") or []
    if br:
        db = pd.DataFrame([{"trait": r["category"], "page type": r["page_type"].replace("_", " "),
                            "result": "identical" if r["identical"] else "DIFFERENT",
                            "outcomes": ", ".join(f"{g}: {o}" for g, o in r["outcomes"].items())} for r in br])
        base = alt.Chart(db).encode(x=alt.X("page type:N", axis=alt.Axis(orient="top", labelAngle=0)), y=alt.Y("trait:N"))
        rect = base.mark_rect(stroke="#f3efe6", strokeWidth=3).encode(
            color=alt.Color("result:N", scale=alt.Scale(domain=["identical", "DIFFERENT"], range=["#1f6f43", "#b42318"]),
                            legend=None), tooltip=["trait:N", "page type:N", "result:N", "outcomes:N"])
        txt = base.mark_text(font="IBM Plex Mono", fontSize=10).encode(text="result:N", color=alt.value("#f3efe6"))
        st.altair_chart(_alt_theme((rect + txt).properties(height=34 * db["trait"].nunique())), width="stretch")

    hc = s.get("handchecked") or []
    if hc:
        st.markdown('<div class="pz-k" style="margin-top:14px">Hand-checked trails</div>' + "".join(
            f'<div class="pz-note"><span class="st {"ok" if x["ok"] else "bad"}">{"✓ match" if x["ok"] else "✗ miss"}</span> '
            f'<span class="mono">{E(x["case"])}</span> · {E(x["verdict"] or "")}</div>' for x in hc), unsafe_allow_html=True)
    f = config.ROOT / "eval" / "results.md"
    if f.exists():
        with st.expander("Full evaluation write-up (eval/results.md)"):
            st.markdown(f.read_text())


def engine_note() -> str:
    m = config.models()
    if m["provider"] == "none":
        return ""
    return (f'<div class="pz-src">Live runs use {E(m["ask"])} (answers with web search) and {E(m["read"])} (reads each page). '
            f'Code checks everything they say.</div>')


# ------------------------------------------------------------------ page

st.markdown(f"""
<div class="pz-top"><span class="pz-logo">Patient Zero</span><span>Case files for statistics an AI cites · RTY Buildathon #2 · Team Mayhem</span></div>
<div class="pz-h1">Your AI cites the last page that repeated a number.<br><em>Patient Zero follows it back to where it came from.</em></div>
<div class="pz-lede">Paste a statistic or ask a question. Patient Zero opens each cited page, finds the exact sentence, follows the link
that page gives as its source, and stops where the evidence stops. A model reads the pages; <b>code checks every quote, number and
link against the saved page</b>, and code decides the verdict.</div>
<div class="pz-facts">
<div><b>40%</b><span>of statistics AI assistants cite trace back to a study that says the same thing</span></div>
<div><b>8%</b><span>trace back to a study that says something different</span></div>
<div><b>51%</b><span>stop at a source nobody can check, or lead nowhere</span></div>
</div>
<div class="pz-src">Source: <a href="https://trakkr.ai/trakkr-research/zombie-stats" target="_blank">Trakkr Zombie Stats</a>, 1,285 statistics from 5 AI assistants, Oct 2026</div>
<div class="pz-k" style="margin:4px 0 8px">One number, three retellings · a real trail Patient Zero followed</div>
<div class="pz-tel">
<div class="card" style="animation-delay:.1s"><div class="yr">Sep 2016 · the original</div><div class="who">blog.google</div>
<div class="say">“53% of <b>visits</b> are <b>likely to be abandoned</b> if pages take longer than 3 seconds to load”</div>
<div class="yr" style="margin-top:6px">n=3.7K sites · March 2016</div></div>
<div class="arr" style="animation-delay:.35s">→</div>
<div class="card" style="animation-delay:.5s"><div class="yr">Sep 2016 · Google's ad blog</div><div class="who">doubleclickbygoogle.com</div>
<div class="say">“53% of <b>mobile site visits are abandoned</b> if pages take longer than 3 seconds to load”</div></div>
<div class="arr" style="animation-delay:.75s">→</div>
<div class="card" style="animation-delay:.9s"><div class="yr">12 Sep 2016 · trade press</div><div class="who">marketingdive.com</div>
<div class="say">“53% of mobile website <b>visitors will leave</b> if a webpage doesn't load within three seconds”</div></div>
<div class="arr" style="animation-delay:1.15s">→</div>
<div class="card gone" style="animation-delay:1.3s"><div class="yr">Today</div><div class="who">the cited link</div>
<div class="say">now redirects to a page without the number. Only the web archive still has it.</div></div>
</div>
""", unsafe_allow_html=True)

ENGINES = {"anthropic": "Claude · Sonnet answers, Haiku reads", "groq": "Groq · open gpt-oss models (free tier, slower)"}
if len(config.available()) > 1:
    choice = st.radio("Engine for live runs (same harness, same code checks)", config.available(), horizontal=True,
                      format_func=ENGINES.get, key="engine")
    config.ENGINE.set(choice)

tabs = st.tabs(["Case files", "Ask an AI", "Check a citation", "Evaluation", "How it works"])

with tabs[0]:
    trails = saved_trails()
    if not trails:
        st.info("No case files yet.")
    else:
        pick = st.radio("Case files: real trails, replayed instantly with no API calls", list(trails), key="case")
        render_trail(trails[pick])

with tabs[1]:
    st.markdown('<div class="pz-k">Ask a question whose answer is a statistic</div>', unsafe_allow_html=True)
    EX = ["What percentage of mobile site visitors leave if a page takes over 3 seconds to load?",
          "What percentage of startups fail?",
          "How much more does it cost to win a new customer than to keep one?",
          "What percentage of salespeople give up after one follow-up?"]
    cols = st.columns(2)
    for i, ex in enumerate(EX):
        if cols[i % 2].button(ex, key=f"ex{i}", width="stretch"):
            st.session_state.q = ex
    q = st.text_input("Question", key="q", placeholder="e.g. What share of online shopping carts are abandoned?",
                      label_visibility="collapsed")
    ok, why = live_allowed()
    if not ok:
        st.caption(why)
    if st.button("Trace it live  →", type="primary", disabled=not ok or not q, key="go_ask"):
        run_live(trace.ask(q))
    st.markdown(engine_note(), unsafe_allow_html=True)

with tabs[2]:
    st.markdown('<div class="pz-k">A sentence with a number, and the page that states it</div>', unsafe_allow_html=True)
    EXC = [("53% of mobile website visitors will leave if a webpage doesn't load within three seconds",
            "https://www.marketingdive.com/news/google-53-of-mobile-users-abandon-sites-that-take-over-3-seconds-to-load/426070/"),
           ("More than 90% of startups fail",
            "https://startupgenome.com/report/why-startups-fail-premature-scaling/why-startups-fail-premature-scaling")]
    c1, c2 = st.columns(2)
    for i, (cl, u) in enumerate(EXC):
        if (c1 if i == 0 else c2).button(f"{cl[:70]}  ·  {urlparse(u).netloc}", key=f"exc{i}", width="stretch"):
            st.session_state.claim, st.session_state.url = cl, u
    claim = st.text_area("Claim", key="claim", height=80)
    url = st.text_input("Page that states it (URL)", key="url")
    fig = st.text_input("Figure (optional; detected automatically)", key="fig")
    ok, why = live_allowed()
    if not ok:
        st.caption(why)
    valid = bool(claim and url.startswith(("http://", "https://")))
    if st.button("Trace it live  →", type="primary", disabled=not ok or not valid, key="go_cite"):
        run_live(trace.check_citation(claim, url, fig))
    st.markdown(engine_note(), unsafe_allow_html=True)

with tabs[3]:
    eval_tab()

with tabs[4]:
    f = config.ROOT / "docs" / "how-it-works.md"
    st.markdown(f.read_text() if f.exists() else "")

st.markdown(f'<div class="pz-foot">Built in four hours at RTY Buildathon #2 by Team Mayhem: Akshaya Guduri, Malyadri Chowdary Marneni, '
            f'Yashraj Airva · <a href="{REPO}" target="_blank">source on GitHub</a> · roadtoycmu</div>', unsafe_allow_html=True)
