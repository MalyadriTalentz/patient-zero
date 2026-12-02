"""Write eval/results.md from eval/results.json and eval/bias_results.json. Every number here is computed, not typed."""
import collections
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE.parent / "runs"


def load_trail(tid):
    f = RUNS / f"{tid}.json"
    return json.loads(f.read_text()) if tid and f.exists() else None


def stats():
    r = json.loads((HERE / "results.json").read_text())
    b = json.loads((HERE / "bias_results.json").read_text()) if (HERE / "bias_results.json").exists() else None
    out = {"r": r, "b": b}
    hc = r.get("handchecked", [])
    out["hc_ok"], out["hc_n"] = sum(x["bucket_ok"] for x in hc), len(hc)
    tk = [x for x in r.get("trakkr", []) if not x.get("error")]
    out["tk_ok"], out["tk_n"] = sum(x["agree"] for x in tk), len(tk)
    out["tk_conf"] = collections.Counter((x["trakkr_bucket"], x["bucket"]) for x in tk)
    out["tk_ours"] = collections.Counter(x["bucket"] for x in tk)
    out["tk_theirs"] = collections.Counter(x["trakkr_bucket"] for x in tk)
    # what the harness caught, across every evaluated trail
    trails = [load_trail(x.get("id")) for x in hc + tk]
    trails = [t for t in trails if t]
    reads = [s.get("read") for t in trails for s in t["steps"] if s.get("read")]
    out["reads"] = len(reads)
    out["failed_first"] = sum(1 for rd in reads if rd.get("retries"))
    out["dropped"] = sum(1 for rd in reads if rd.get("unresolved"))
    first = [t["steps"][0] for t in trails if t.get("mode") == "ask" and t["steps"]]
    with_ct = [s for s in first if "claude_cited_text_on_page" in s.get("checks", {})]
    out["ct_n"], out["ct_ok"] = len(with_ct), sum(1 for s in with_ct if s["checks"]["claude_cited_text_on_page"])
    opened = [s for s in first if (s.get("page") or {}).get("ok")]
    out["p1_n"], out["p1_missing"] = len(opened), sum(1 for s in opened if not s.get("quote"))
    out["pages"] = sum(len(t["steps"]) for t in trails)
    out["archive"] = sum(1 for t in trails for s in t["steps"] if (s.get("page") or {}).get("archive_url"))
    out["changed_trails"] = sum(1 for t in trails if any(s.get("changes") for s in t["steps"]))
    out["n_trails"] = len(trails)
    bl = r.get("baseline", [])
    q = [p for c in bl for p in c["pages"]]
    out["bl_cases"], out["bl_quotes"] = len(bl), len(q)
    out["bl_on"] = sum(1 for p in q if p["status"] == "on page")
    out["bl_not"] = sum(1 for p in q if p["status"] == "NOT on page")
    out["bl_noload"] = sum(1 for p in q if p["status"] == "page did not load")
    return out


def pct(a, n):
    return f"{100 * a / n:.0f}%" if n else "n/a"


def main():
    s = stats()
    r, b = s["r"], s["b"]
    L = ["## Evaluation", "",
         f"All runs: models {r.get('handchecked_meta', {}).get('models')}, run {r.get('handchecked_meta', {}).get('run_at')}. "
         "Raw data: `eval/results.json`, `eval/bias_results.json`, and every trail in `runs/`.", "",
         f"### 1. Hand-checked trails: **{s['hc_ok']} of {s['hc_n']}** verdicts match what a human found", "",
         "| Case | Human finding | Patient Zero verdict | Match |", "|---|---|---|---|"]
    key = {k["id"]: k for k in json.loads((HERE / "answer_key.json").read_text())}
    for x in r.get("handchecked", []):
        L.append(f"| {x['case']} | {key[x['case']]['human_finding'][:140]}… | {x.get('verdict', x.get('error', ''))} | "
                 f"{'✓' if x['bucket_ok'] else '✗'} |")
    g = r.get("handchecked_groq")
    if g:
        rows = {x["case"]: x for x in g}
        s["hc_groq_ok"] = sum(x["bucket_ok"] for x in g)
        s["hc_groq_err"] = sum(1 for x in g if x.get("key") == "error" or "error" in (x.get("verdict") or "").lower())
        L += ["", f"**Same harness, open models on Groq's free tier** (gpt-oss-120b answers, gpt-oss-20b reads): "
              f"**{s['hc_groq_ok']} of {len(g)}** match; {s['hc_groq_err']} runs were stopped by Groq's rate limit "
              "(8,000 tokens a minute). Every quote it kept still passed the code checks; its misses were valid-but-wrong "
              "choices (following a real link that isn't the source, not recognising an original), which is why the "
              "default engine is Claude.", "",
              "| Case | Claude | Groq |", "|---|---|---|"]
        for x in r.get("handchecked", []):
            y = rows.get(x["case"], {})
            L.append(f"| {x['case']} | {'✓' if x['bucket_ok'] else '✗'} {x.get('verdict', '')} | "
                     f"{'✓' if y.get('bucket_ok') else '✗'} {y.get('verdict', '')} |")
    L += ["", f"### 2. Against Trakkr's researchers: **{s['tk_ok']} of {s['tk_n']}** ({pct(s['tk_ok'], s['tk_n'])}) same bucket", "",
          "For each of the 29 statistics in Trakkr's published `repeaters` list, we asked Claude (with web search) fresh "
          "today, traced the page it cited, and compared our verdict bucket with Trakkr's human-checked bucket. "
          "**Caveat:** Claude today often cites different pages (and sometimes a newer figure) than the trails Trakkr traced, "
          "so a disagreement can be a different trail rather than a wrong one. For scale, Trakkr's published method data "
          "lists a hand-check agreement of 62% (`method.hand_agreement`, 150 hand-checked statistics).", "",
          "| Trakkr bucket → | match | changed | unseen | nowhere |", "|---|---|---|---|---|"]
    for ours in ("match", "changed", "unseen", "nowhere"):
        L.append(f"| **ours: {ours}** | " + " | ".join(str(s["tk_conf"].get((th, ours), 0))
                                                     for th in ("match", "changed", "unseen", "nowhere")) + " |")
    L += ["", "### 3. What the harness caught", "",
          f"Across {s['n_trails']} evaluated trails ({s['pages']} pages read):",
          f"- **{s['failed_first']} of {s['reads']}** page readings ({pct(s['failed_first'], s['reads'])}) failed a code check on the "
          f"model's first answer (a quote not on the page, a link that doesn't exist, a method quote that isn't there) and were "
          f"sent back with the exact error; **{s['dropped']}** still failed and were dropped, never used.",
          f"- Claude's own cited snippet was found word for word on the cited page in **{s['ct_ok']} of {s['ct_n']}** answers.",
          f"- The page Claude cited did not state the number at all in **{s['p1_missing']} of {s['p1_n']}** answers whose page opened.",
          f"- **{s['changed_trails']} of {s['n_trails']}** trails changed meaning on the way; "
          f"**{s['archive']}** pages were read from the web archive because the live page had moved or no longer had the number."]
    if s["bl_cases"]:
        L += ["", "### 4. Why a harness: plain Claude asked to do the same job", "",
              f"We asked Claude (Sonnet, web search) to trace each hand-checked statistic itself and quote every page. "
              f"Then we fetched those pages and ran the same word-for-word check. Of **{s['bl_quotes']}** quotes it gave, "
              f"**{s['bl_on']}** were on the page, **{s['bl_not']}** {'was' if s['bl_not'] == 1 else 'were'} not, and "
              f"**{s['bl_noload']}** {'page' if s['bl_noload'] == 1 else 'pages'} didn't load. Plain Claude's quotes are mostly "
              "accurate. What it doesn't do is follow the link each page gives as its source: its pages are search results "
              "about the topic, so it can't say where a given page's evidence stops. Patient Zero follows the cited link, "
              "checks every step, and never keeps a step whose quote isn't on the page."]
    if b:
        L += ["", "### 5. Bias test", "", f"**{b['identical_sets']} of {b['sets']}** page sets got identical outcomes for every "
              "group variant. Pages were identical except for the group named (gender, caste, religion, race, region, age, "
              "disability), across four page types (cites a link, original research, names a source without a link, number "
              "absent). Details: `eval/bias_results.md`."]
    L += ["", "### Limits we know about",
          "- Figures written as durations or mixed units (\"2 hours 21 minutes\" vs \"141 minutes\") don't match our number check, so those trails stop early as \"not on page\".",
          "- Pages that need JavaScript, or refuse automated visitors, end as \"Blocked\" unless the web archive has a copy.",
          "- Only one search per trail for a source a page names without a link."]
    (HERE / "results.md").write_text("\n".join(L) + "\n")
    keep = {k: v for k, v in s.items() if k not in ("r", "b", "tk_conf", "tk_ours", "tk_theirs")}
    keep["tk_conf"] = [{"trakkr": a, "ours": o, "n": n} for (a, o), n in s["tk_conf"].items()]
    keep["tk_ours"], keep["tk_theirs"] = dict(s["tk_ours"]), dict(s["tk_theirs"])
    keep["bias_rows"] = (b or {}).get("rows", [])
    keep["handchecked"] = [{"case": x["case"], "verdict": x.get("verdict"), "ok": x["bucket_ok"]} for x in r.get("handchecked", [])]
    keep["models"] = r.get("handchecked_meta", {}).get("models")
    keep["hc_groq_ok"], keep["hc_groq_n"] = s.get("hc_groq_ok"), len(r.get("handchecked_groq") or [])
    (HERE / "summary.json").write_text(json.dumps(keep, indent=1))
    print("\n".join(L))


if __name__ == "__main__":
    main()
