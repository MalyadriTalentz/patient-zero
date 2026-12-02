"""Research agent views for the Streamlit app. Pure functions: run dict -> HTML / Markdown."""
import html
import json

E = html.escape

CSS = """<style>
.rx-head{border-left:8px solid var(--c,#57534e);background:#f9fafb;padding:12px 18px;margin:10px 0 12px}
.rx-head .q{font:400 1.5rem/1.2 'Inter',system-ui,sans-serif}
.rx-head .m{font:.72rem 'IBM Plex Mono',monospace;color:var(--muted);margin-top:4px;text-transform:uppercase;letter-spacing:.06em}
.rx-v{font:400 2rem/1.1 'Inter',system-ui,sans-serif;color:var(--c)}
.rx-grade{display:inline-flex;gap:3px;vertical-align:middle;margin-left:10px}
.rx-grade i{width:18px;height:10px;border:1px solid var(--ink);display:inline-block}
.rx-grade i.on{background:var(--ink)}
.rx-cols{display:grid;grid-template-columns:1.05fr 1fr;gap:18px;margin:8px 0 14px}
.rx-k{font:600 .68rem 'IBM Plex Mono',monospace;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin:0 0 8px;display:flex;justify-content:space-between}
.rx-stage{display:grid;grid-template-columns:18px 1fr auto;gap:8px;align-items:start;padding:6px 0;border-bottom:1px dotted var(--rule)}
.rx-dot{width:12px;height:12px;border-radius:50%;border:2px solid var(--ink);margin-top:4px}
.rx-dot.done{background:var(--green);border-color:var(--green)}
.rx-dot.flagged{background:var(--amber);border-color:var(--amber)}
.rx-dot.running{border-color:var(--amber);animation:pulse 1s infinite}
.rx-dot.todo{border-color:var(--rule)}
.rx-stage b{font-weight:600;font-size:.9rem}.rx-stage .d{font-size:.8rem;color:#3b3833}
.rx-fix{font:.66rem 'IBM Plex Mono',monospace;background:var(--amber);color:#fff;padding:1px 6px;white-space:nowrap}
.rx-feed{max-height:420px;overflow:auto;border-left:2px solid var(--ink);padding-left:12px}
.rx-chk{display:grid;grid-template-columns:20px 1fr;gap:6px;font-size:.8rem;padding:4px 0;border-bottom:1px dotted var(--rule);animation:rise .3s ease both}
.rx-chk .s{font:600 .8rem 'IBM Plex Mono',monospace}
.rx-chk.ok .s{color:var(--green)}.rx-chk.minor .s{color:var(--muted)}.rx-chk.major .s,.rx-chk.blocker .s{color:var(--red)}
.rx-chk .n{font-weight:600}.rx-chk .f{font:.68rem 'IBM Plex Mono',monospace;color:var(--amber)}
.rx-tools{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 14px}
.rx-tool{font:.72rem 'IBM Plex Mono',monospace;padding:4px 8px;border:1px solid var(--ink);cursor:help}
.rx-tool.on{background:var(--ink);color:var(--paper)}
.rx-tool.off{border-color:var(--rule);color:#a39d91;text-decoration:line-through}
.rx-frame{display:grid;grid-template-columns:1fr 1fr;gap:10px 18px;margin:6px 0 14px}
.rx-frame div{border-top:2px solid var(--ink);padding-top:6px;font-size:.88rem}
.rx-frame .t{font:600 .66rem 'IBM Plex Mono',monospace;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);display:block}
.rx-ans{font:400 1.25rem/1.4 'Inter',system-ui,sans-serif;margin:6px 0 10px}
.rx-claim{font-size:.92rem;padding:5px 0;border-bottom:1px dotted var(--rule)}
.rx-e{font:600 .68rem 'IBM Plex Mono',monospace;background:var(--hl);padding:0 4px;margin-left:3px}
.rx-ev{display:grid;grid-template-columns:44px 1fr;gap:10px;padding:8px 0;border-bottom:1px solid var(--rule);font-size:.86rem}
.rx-ev .id{font:400 1.5rem/1 'Inter',system-ui,sans-serif}
.rx-st{font:600 .64rem 'IBM Plex Mono',monospace;text-transform:uppercase;letter-spacing:.06em;padding:1px 5px;color:#fff}
.rx-st.supports{background:var(--green)}.rx-st.contradicts{background:var(--red)}.rx-st.mixed,.rx-st.neutral{background:var(--grey)}
.rx-ev .qt{font-family:'Inter',system-ui,sans-serif;font-size:1.02rem;margin:3px 0}
.rx-ev .mt{font:.68rem 'IBM Plex Mono',monospace;color:var(--muted)}
.rx-bias{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:6px 0 12px}
.rx-bias div{border-top:3px solid var(--green);padding:6px 0;font-size:.8rem}
.rx-bias div.no{border-color:var(--amber)}
.rx-bias b{display:block;font-size:.86rem}
.rx-run{font:.8rem 'IBM Plex Mono',monospace;color:var(--amber);margin:6px 0}
.rx-head{border-left:0;background:transparent;padding:0;margin:0 0 18px}
.rx-head .q{font:600 1.7rem/1.25 'Inter',sans-serif;letter-spacing:-.02em;margin-bottom:10px}
.rx-chips{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.rx-chip{font:500 .78rem 'Inter',sans-serif;border:1px solid var(--rule);border-radius:999px;padding:3px 10px;color:#374151;background:#fff}
.rx-chip.v{background:var(--c);border-color:var(--c);color:#fff;font-weight:600}
.rx-grade i{border-radius:2px;border-color:#9ca3af}.rx-grade i.on{background:var(--ink);border-color:var(--ink)}
.rx-ans{font:400 1.05rem/1.6 'Inter',sans-serif;margin:2px 0 14px;color:var(--ink)}
.rx-claim{border-bottom:1px solid var(--rule);padding:8px 0;line-height:1.5}
.rx-e{background:#eef2ff;color:#3730a3;border-radius:4px;padding:1px 5px;font-weight:500}
.rx-k{letter-spacing:.05em;font-family:'Inter',sans-serif}
.rx-src{display:block;border:1px solid var(--rule);border-radius:10px;padding:8px 10px;margin-bottom:6px;text-decoration:none!important;color:var(--ink)!important;background:#fff}
.rx-src:hover{border-color:#9ca3af}
.rx-src .t{font-size:.82rem;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.rx-src .m{font:.68rem 'IBM Plex Mono',monospace;color:var(--muted);margin-top:3px}
.rx-src .d{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}
.rx-ev .id{font:600 1rem 'Inter',sans-serif;color:var(--muted)}
.rx-ev .qt{font:400 .95rem/1.5 'Inter',sans-serif;border-left:3px solid var(--rule);padding-left:10px;color:#374151}
.rx-st{border-radius:4px}.rx-tool{border-radius:6px;border-color:var(--rule)}.rx-tool.on{border-color:var(--ink)}
.rx-feed{border-left:1px solid var(--rule)}.rx-fix{border-radius:4px}
.rx-frame div{border-top:1px solid var(--rule)}.rx-bias div{border-top-width:2px}
.rx-run{font:500 .9rem 'Inter',sans-serif;color:var(--ink);margin:8px 0}
svg{border-radius:10px}
@media (max-width:760px){.rx-cols,.rx-frame{grid-template-columns:1fr}.rx-bias{grid-template-columns:1fr 1fr}}
</style>"""

VCOL = {"supported": "#1f6f43", "refuted": "#b42318", "mixed": "#b4470c", "insufficient": "#57534e"}
VTXT = {"supported": "Supported", "refuted": "Refuted", "mixed": "Mixed evidence", "insufficient": "Not enough evidence"}
PLAN = [("frame", "Frame the question"), ("search", "Search for and against"), ("read", "Read and quote every source"),
        ("trace", "Trace statistics to their origin"), ("data", "Analyse your data"),
        ("analysis", "Hold out a validation set; test the hypothesis"), ("synthesis", "Synthesize, peer review, fix")]
SYM = {"ok": "✓", "minor": "·", "major": "✗", "blocker": "✗"}


def grade_html(g):
    if not g:
        return ""
    return (f'<span title="{E("; ".join(g["why"]))}">{E(g["label"])} certainty <span class="rx-grade" style="margin-left:4px">' + "".join(
        f'<i class="{"on" if i < g["level"] else ""}"></i>' for i in range(4)) + '</span></span>')


def head_html(r, status=""):
    syn = r.get("synthesis") or {}
    v, a, st_ = syn.get("verdict"), r.get("analysis") or {}, r.get("stability")
    kept = sum(1 for e in r.get("evidence", []) if e.get("included"))
    chips = []
    if v:
        chips.append(f'<span class="rx-chip v" style="--c:{VCOL[v]}" title="Verdict on the hypothesis: {E((r.get("frame") or {}).get("hypothesis", ""))}">{E(VTXT[v])}</span>')
        chips.append(f'<span class="rx-chip">{grade_html(r.get("grade"))}</span>')
    else:
        chips.append(f'<span class="rx-chip"><span class="pz-dot"></span> {E(status or "Working…")}</span>')
    chips.append(f'<span class="rx-chip">{kept} of {len(r.get("sources", []))} sources used</span>')
    chips.append(f'<span class="rx-chip">{len(r.get("validator", []))} checks</span>')
    if st_:
        chips.append(f'<span class="rx-chip">same verdict in {st_["same_verdict"]} of {st_["finished"]} runs</span>')
    if r.get("secs"):
        chips.append(f'<span class="rx-chip">{r["secs"]:.0f} s</span>')
    return f'<div class="rx-head"><div class="q">{E(r["question"])}</div><div class="rx-chips">{"".join(chips)}</div></div>'


def sources_html(r):
    """Compact source list beside the answer: stance dot, title, where it was read from."""
    srcs = {s["id"]: s for s in r.get("sources", [])}
    col = {"supports": "#1f6f43", "contradicts": "#b42318"}
    rows = []
    for e in r.get("evidence", []):
        if not e.get("included"):
            continue
        s = srcs[e["source"]]
        rows.append(f'<a class="rx-src" href="{E(s["url"])}" target="_blank" rel="noopener" title="{E(e["finding"])}">'
                    f'<div class="t"><b>{E(e["eid"])}</b> {E(s.get("title") or s["site"])}</div>'
                    f'<div class="m"><span class="d" style="background:{col.get(e["stance"], "#9ca3af")}"></span>{E(e["stance"])} · '
                    f'{E(s["site"])} · {E(e.get("basis", ""))}</div></a>')
    return f'<div class="rx-k"><span>Sources</span><span>{len(rows)}</span></div>' + "".join(rows)


def tools_html(r):
    if not r.get("tools"):
        return ""
    return ('<div class="rx-k">Tools this question switched on (hover for why)</div><div class="rx-tools">' + "".join(
        f'<span class="rx-tool {"on" if t["on"] else "off"}" title="{E(t["what"] + " · " + t["why"])}">{E(t["name"])}</span>'
        for t in r["tools"]) + "</div>")


def pipeline_html(r):
    on = {t["key"] for t in r.get("tools", []) if t["on"]} or {"frame"}
    got = {s["key"]: s for s in r.get("stages", [])}
    rows = []
    for k, title in PLAN:
        if k in ("trace", "data") and k not in on and k not in got:
            continue
        s = got.get(k, {"status": "todo", "detail": "", "rounds": 0})
        fix = f'<span class="rx-fix">fixed ×{s["rounds"]}</span>' if s.get("rounds") else ""
        rows.append(f'<div class="rx-stage"><span class="rx-dot {s["status"]}"></span><div><b>{E(title)}</b>'
                    f'<div class="d">{E(s.get("detail", ""))[:180]}</div></div>{fix}</div>')
    return '<div><div class="rx-k"><span>Researcher agent</span><span>pipeline</span></div>' + "".join(rows) + "</div>"


def feed_html(r, limit=40):
    v = r.get("validator", [])
    bad = sum(1 for x in v if not x["ok"] and x["severity"] in ("major", "blocker"))
    rows = "".join(
        f'<div class="rx-chk {x["severity"]}"><span class="s">{SYM[x["severity"]]}</span><div><span class="n">{E(x["check"])}</span> '
        f'<span class="mt">{E(x["stage"])}</span><div>{E(x["detail"])[:220]}</div>'
        + (f'<div class="f">→ {E(x["fix"])}</div>' if x.get("fix") else "") + "</div></div>"
        for x in list(reversed(v))[:limit])
    return (f'<div><div class="rx-k"><span>Validator agent · running in parallel</span><span>{len(v) - bad} ✓ · {bad} ✗</span></div>'
            f'<div class="rx-feed">{rows or "<div class=d>waiting for the first stage…</div>"}</div></div>')


def live_html(r, status=""):
    return CSS + head_html(r, status) + tools_html(r) + f'<div class="rx-cols">{pipeline_html(r)}{feed_html(r)}</div>'


def frame_html(f):
    if not f:
        return ""
    defs = "; ".join(f'<b>{E(d["term"])}</b>: {E(d["definition"])}' for d in f.get("definitions", [])[:4])
    cells = [("Research question", E(f["research_question"])), ("Type", E(f["question_type"])),
             ("H1", E(f["hypothesis"])), ("H0", E(f["null_hypothesis"])),
             ("Would refute H1", E(f["falsification"])), ("Population · outcome", E(f["population"]) + " · " + E(f["outcome"])),
             ("Definitions", defs), ("Searched against", E(" · ".join(f.get("queries_against", []))))]
    return '<div class="rx-frame">' + "".join(f'<div><span class="t">{k}</span>{v}</div>' for k, v in cells) + "</div>"


RANK = {"meta-analysis or systematic review": 5, "randomised experiment": 4, "observational study": 3, "official statistics": 3,
        "survey": 2, "qualitative study": 2, "modelling or simulation": 2}


def evidence_map(r):
    """Every kept source as a dot: left = against H1, right = for. Size = strength of design. Ring = held-out set."""
    ev = [e for e in r.get("evidence", []) if e.get("included")]
    if not ev:
        return ""
    W, H = 760, 150
    xpos = {"contradicts": 0.16, "mixed": 0.5, "neutral": 0.5, "supports": 0.84}
    col = {"contradicts": "#b42318", "supports": "#1f6f43", "mixed": "#57534e", "neutral": "#8a8478"}
    seen, dots = {}, []
    for e in ev:
        st = e["stance"]
        i = seen[st] = seen.get(st, -1) + 1
        x = W * xpos[st] + ((i % 4) - 1.5) * 42
        y = 52 + (i // 4) * 44
        rr = 7 + 3 * RANK.get(e["study_type"], 1)
        val = e.get("set") == "validation"
        tip = f'{e["eid"]} · {e["stance"]} · {e["study_type"]}' + (" · held out" if val else "") + f' — {e["finding"]}'
        fill = "none" if val else col[st]
        dots.append(f'<g><title>{E(tip)}</title><circle cx="{x:.0f}" cy="{y}" r="{rr}" fill="{fill}" fill-opacity=".9" '
                    f'stroke="{col[st]}" stroke-width="{3 if val else 1}"{" stroke-dasharray=\"4 3\"" if val else ""}/>'
                    f'<text x="{x:.0f}" y="{y + 4}" text-anchor="middle" font-size="11" font-family="IBM Plex Mono" '
                    f'fill="{col[st] if val else "#fff"}">{E(e["eid"])}</text></g>')
    H = max(H, 52 + (max(seen.values()) // 4 + 1) * 44)
    a = r.get("analysis") or {}
    return (f'<div class="rx-k"><span>Evidence map · size = strength of study design · dashed ring = held-out validation set</span>'
            f'<span>{a.get("contradicts", 0)} against · {a.get("mixed", 0)} mixed · {a.get("supports", 0)} for</span></div>'
            f'<svg viewBox="0 0 {W} {H}" width="100%" style="background:#f9fafb;border:1px solid var(--rule)">'
            f'<line x1="{W/2}" y1="14" x2="{W/2}" y2="{H - 6}" stroke="#e5e7eb" stroke-dasharray="3 4"/>'
            f'<text x="12" y="22" font-size="11" font-family="IBM Plex Mono" fill="#b42318">← AGAINST H1</text>'
            f'<text x="{W - 12}" y="22" text-anchor="end" font-size="11" font-family="IBM Plex Mono" fill="#1f6f43">FOR H1 →</text>'
            + "".join(dots) + "</svg>")


def _forest(rows, null, pooled=None):
    rows = rows + ([{"id": "Pooled", "value": pooled["estimate"], "lo": pooled["ci"][0], "hi": pooled["ci"][1]}] if pooled else [])
    lo, hi = min([x["lo"] for x in rows] + [null]), max([x["hi"] for x in rows] + [null])
    pad = (hi - lo) * .08 or .1
    lo, hi = lo - pad, hi + pad
    W, L, H = 760, 70, 34 + 26 * len(rows)

    def X(v):
        return L + (W - L - 160) * (v - lo) / (hi - lo)
    g = [f'<line x1="{X(null):.0f}" y1="10" x2="{X(null):.0f}" y2="{H - 18}" stroke="#111827" stroke-dasharray="3 3"/>',
         f'<text x="{X(null):.0f}" y="{H - 4}" text-anchor="middle" font-size="10" font-family="IBM Plex Mono" fill="#6b7280">no effect ({null:g})</text>']
    for i, x in enumerate(rows):
        y, last = 24 + 26 * i, x["id"] == "Pooled"
        col = "#b4470c" if last else "#111827"
        g.append(f'<g><title>{E(x.get("outcome", "") + " · " + x.get("design", ""))}</title>'
                 f'<text x="8" y="{y + 4}" font-size="12" font-family="IBM Plex Mono" font-weight="{600 if last else 400}" fill="{col}">{E(x["id"])}</text>'
                 f'<line x1="{X(x["lo"]):.0f}" y1="{y}" x2="{X(x["hi"]):.0f}" y2="{y}" stroke="{col}" stroke-width="{3 if last else 1.5}"/>'
                 + (f'<path d="M{X(x["value"]) - 8:.0f} {y} L{X(x["value"]):.0f} {y - 7} L{X(x["value"]) + 8:.0f} {y} L{X(x["value"]):.0f} {y + 7}Z" fill="{col}"/>'
                    if last else f'<rect x="{X(x["value"]) - 4:.0f}" y="{y - 4}" width="8" height="8" fill="{col}"/>')
                 + f'<text x="{W - 150}" y="{y + 4}" font-size="11" font-family="IBM Plex Mono" fill="{col}">{x["value"]:.2f} [{x["lo"]:.2f}, {x["hi"]:.2f}]</text></g>')
    return f'<svg viewBox="0 0 {W} {H}" width="100%" style="background:#f9fafb;border:1px solid var(--rule)">{"".join(g)}</svg>'


def forest_html(r):
    """Effect sizes exactly as the sources state them (each number checked on the source), one plot per measure.
    A pooled diamond appears only where primary studies could honestly be pooled."""
    a = r.get("analysis") or {}
    pl, effs = a.get("pooled"), a.get("effects")
    if effs is None and not pl:
        return ""
    effs = effs or pl["studies"]
    if not effs:
        return ('<div class="rx-claim"><b>No effect sizes to show:</b> no kept source stated an effect size with a 95% interval. '
                'The vote count is direction only.</div>')
    out = []
    for metric in dict.fromkeys(x["metric"] for x in effs):
        rows = [x for x in effs if x["metric"] == metric]
        null = 1.0 if "ratio" in metric else 0.0
        mine = pl if pl and pl["metric"] == metric else None
        note = (f'pooled {mine["k"]} primary studies · random effects · I² = {mine["i2"]:.0f}%'
                + ("" if "robust" not in mine else " · holds without any one study" if mine["robust"] else " · changes if one study is removed")
                if mine else "as reported · not pooled")
        out.append(f'<div class="rx-k" style="margin-top:14px"><span>Effect sizes · {E(metric)} · hover a row for its outcome</span><span>{note}</span></div>'
                   + _forest(rows, null, mine))
    return "".join(out)


def stability_html(r):
    st = r.get("stability")
    if not st:
        return ""
    cells = "".join(f'<span class="rx-tool {"on" if x.get("verdict") == st["runs"][0]["verdict"] else "off"}" style="text-decoration:none" '
                    f'title="run {E(str(x.get("id")))} · sources shared with run 1: {x.get("overlap", "?")}">'
                    f'run {i + 1}: {E(VTXT.get(x.get("verdict"), x.get("error", "failed")))}</span>' for i, x in enumerate(st["runs"]))
    return (f'<div class="rx-k"><span>Stability · the whole research repeated independently</span>'
            f'<span>{st["same_verdict"]} of {st["finished"]} same verdict</span></div><div class="rx-tools">{cells}</div>')


def answer_html(r):
    syn = r.get("synthesis")
    if not syn:
        return ""
    claims = "".join(f'<div class="rx-claim">{E(c["text"])}' + "".join(f'<span class="rx-e">{E(x)}</span>' for x in c.get("evidence", []))
                     + "</div>" for c in syn.get("claims", []))
    lim = syn.get("limitations", []) + syn.get("minor", [])
    un = syn.get("unresolved") or []
    a = r.get("analysis") or {}
    val = ""
    if "validation_agrees" in a and a["validation_agrees"] is None:
        val = '<div class="rx-claim"><b>Held-out check not possible:</b> only one study was held out, too few to test the conclusion.</div>'
    elif "validation_agrees" in a:
        val = (f'<div class="rx-claim"><b>{"✓ Holds" if a["validation_agrees"] else "✗ Does not hold"} on the held-out set</b> '
               f'({a["validation"]} sources the synthesis never saw; evidence direction {a.get("direction_validation", 0):+.2f})</div>')
    return (f'<div class="rx-ans">{E(syn["answer"])}</div>{claims}{val}'
            + (f'<div class="rx-claim" style="color:var(--red)"><b>Unresolved after {2} fix rounds:</b> '
               + "; ".join(E(i["problem"]) for i in un) + "</div>" if un else "")
            + (f'<div class="rx-claim"><b>Limitations.</b> {E(" ".join(lim))}</div>' if lim else "")
            + f'<div class="rx-claim"><b>What would change this.</b> {E(syn.get("would_change_mind", ""))}</div>')


def evidence_html(r):
    srcs = {s["id"]: s for s in r.get("sources", [])}
    out = []
    for e in r.get("evidence", []):
        if not e.get("included"):
            continue
        s = srcs[e["source"]]
        tr = e.get("trace")
        doi = s.get("doi_check") or {}
        meta = " · ".join(x for x in [s["site"], e["study_type"], f'n = {e["sample_size"]}' if e.get("sample_size") else "",
                                      str(e.get("year") or s.get("year") or ""), "held out" if e.get("set") == "validation" else "discovery set",
                                      "quote ✓ on source", "DOI ✓ Crossref" if doi.get("exists") else "", e.get("basis", ""),
                                      f'blind re-read: {e["stance_second"]}' if e.get("stance_second") else "",
                                      f'risk of bias: {e["rob"]["level"]}' if e.get("rob") else ""] if x)
        out.append(f'<div class="rx-ev"><div class="id">{E(e["eid"])}</div><div><span class="rx-st {e["stance"]}">{E(e["stance"])}</span> '
                   f'{E(e["finding"])}<div class="qt">“{E(e["quote"][:400])}”</div><div class="mt">{E(meta)} · '
                   f'<a href="{E(s["url"])}" target="_blank">open ↗</a></div>'
                   + (f'<div class="mt" style="color:var(--amber)">Statistic traced: {E(tr["verdict"])} ({E(" → ".join(p or "?" for p in tr["pages"]))})</div>' if tr else "")
                   + (f'<div class="mt">Effect: {E(e["effect"]["metric"])} {e["effect"]["value"]:g} [{e["effect"]["lo"]:g}, {e["effect"]["hi"]:g}] · numbers ✓ in source</div>' if e.get("effect") else "")
                   + (f'<div class="mt">Risk of bias ({E(e["rob"]["level"])}, model-read checklist): {E("; ".join(e["rob"]["why"]))}</div>' if (e.get("rob") or {}).get("why") else "")
                   + (f'<div class="mt">Limitation: {E(e.get("limitations", ""))}</div>' if e.get("limitations") else "") + "</div></div>")
    dropped = [e for e in r.get("evidence", []) if not e.get("included")]
    if dropped:
        out.append(f'<div class="mt" style="padding:8px 0">Not used: ' + "; ".join(
            f'{E(srcs[e["source"]]["site"])} ({E(e.get("why", ""))})' for e in dropped) + "</div>")
    return "".join(out)


def bias_html(r):
    return '<div class="rx-bias">' + "".join(
        f'<div class="{"" if b["ok"] else "no"}"><b>{"✓" if b["ok"] else "!"} {E(b["check"])}</b>{E(b["detail"])}</div>'
        for b in r.get("bias", [])) + "</div>"


def data_html(r):
    d = r.get("data_test") or {}
    res = d.get("result")
    if not res:
        return ""
    eff = f'd = {res["effect_d"]:.2f}' if "effect_d" in res else f'r = {res["r"]:.2f}'
    return (f'<div class="rx-frame"><div><span class="t">Test (configured by the agent, checked by code)</span>{E(res["test"])}'
            f'{" · " + E(" vs ".join(res.get("groups", []))) if res.get("groups") else ""}</div>'
            f'<div><span class="t">Result</span>t = {res["t"]:.2f}, df = {res["df"]:.1f}, <b>p = {res["p"]:.3g}</b>, {eff}, n = {res["n"]}</div></div>')


def to_markdown(r):
    syn, f, g = r.get("synthesis") or {}, r.get("frame") or {}, r.get("grade") or {}
    a = r.get("analysis") or {}
    L = [f"# {r['question']}", "", f"**Verdict on H1:** {VTXT.get(syn.get('verdict'), '?')} · **Certainty:** {g.get('label')} ({'; '.join(g.get('why', []))})", "",
         syn.get("answer", ""), "", "## Findings"]
    L += [f"- {c['text']} [{', '.join(c.get('evidence', []))}]" for c in syn.get("claims", [])]
    L += ["", "## Hypotheses", f"- H1: {f.get('hypothesis')}", f"- H0: {f.get('null_hypothesis')}", f"- Would refute H1: {f.get('falsification')}",
          "", "## Methods",
          f"- Searches for: {'; '.join(f.get('queries_for', []))}", f"- Searches against: {'; '.join(f.get('queries_against', []))}",
          f"- Scholarly: {'; '.join(f.get('scholarly_queries', []))}",
          f"- {len(r.get('sources', []))} sources found; {sum(1 for e in r.get('evidence', []) if e.get('included'))} kept after code checks (quote found word for word on the source; DOI exists in Crossref).",
          f"- Held-out validation set: {a.get('validation', 0)} sources; conclusion {'holds' if a.get('validation_agrees') else 'not testable (too few held-out studies)' if a.get('validation_agrees') is None else 'does not hold'} on it.",
          f"- Vote count: {a.get('supports')} studies for vs {a.get('contradicts')} against, sign test p = {a.get('sign_test_p', 1):.3g}. Direction only: it ignores effect size and study size, so it is not a meta-analysis.",
          f"- Meta-analysis: {('%d studies, %s %.2f [%.2f, %.2f], I2 %.0f%%' % (a['pooled']['k'], a['pooled']['metric'], a['pooled']['estimate'], *a['pooled']['ci'], a['pooled']['i2'])) if a.get('pooled') else 'not possible (too few comparable effect sizes)'}.",
          f"- Stability: {('%d of %d independent runs gave the same verdict' % (r['stability']['same_verdict'], r['stability']['finished'])) if r.get('stability') else 'not run'}.",
          f"- Blind second read: {a.get('second_read_agree', '?')} of {a.get('second_read_n', '?')} stances confirmed by a second model that saw only the quotes.",
          f"- Source flow: {(r.get('report') or {}).get('flow')}.",
          f"- Models: {r.get('models')}. Run {r.get('id')}, {r.get('started')}.",
          "", "## Limitations"] + [f"- {x}" for x in syn.get("limitations", []) + syn.get("minor", [])]
    L += ["", "## Validator log"] + [f"- {'PASS' if v['ok'] else v['severity'].upper()} · {v['stage']} · {v['check']}: {v['detail']}" for v in r.get("validator", [])]
    L += ["", "## References"] + [f"- [{x['eid']}] {x['ref']}{' (verified)' if x['verified'] else ''}" for x in (r.get("report") or {}).get("references", [])]
    return "\n".join(L) + "\n"


def methods_md(r):
    f = r.get("frame") or {}
    srcs = r.get("sources", [])
    rows = "\n".join(f"| {s['id']} | {s['site']} | {s['kind']} | found by: {s['found_by']} | {s.get('via', '')} |" for s in srcs)
    fl = (r.get("report") or {}).get("flow")
    flow = ("**Source flow:** " + " → ".join(f"{v} {k}" for k, v in fl.items()) + "\n\n") if fl else ""
    return flow + (f"**Run** `{r['id']}` · started {r['started']} · models {json.dumps(r.get('models'))} · "
            f"{r.get('model_calls', '?')} model calls\n\n**Queries for:** {'; '.join(f.get('queries_for', []))}  \n"
            f"**Queries against:** {'; '.join(f.get('queries_against', []))}  \n**Scholarly:** {'; '.join(f.get('scholarly_queries', []))}\n\n"
            f"| id | site | kind | how found | read via |\n|---|---|---|---|---|\n{rows}")
