"""Evaluation. Run: python eval/run_eval.py [handchecked] [trakkr] [baseline]

handchecked  Trails from hand-checked starting pages, compared with what a human found (answer_key.json).
trakkr       Ask Claude each of the 29 statistics in the Trakkr Zombie Stats study, trace it, and compare our
             verdict bucket with the bucket Trakkr's researchers assigned.
baseline     Checkability: ask plain Claude (web search) to trace each hand-checked statistic and quote every
             page; fetch those pages and check the quotes with the same code check Patient Zero uses.
Results go to eval/results.json and are summarised in eval/results.md. Nothing is invented: failures are listed.
"""
import json
import pathlib
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from patientzero import config, fetch, llm, trace  # noqa: E402
from patientzero.textcheck import quote_on_page  # noqa: E402

HERE = ROOT / "eval"
OUT = HERE / "results.json"
TRAKKR_URL = "https://trakkr.ai/data/zombie-stats.json"


def _last(gen):
    t = None
    for ev in gen:
        t = ev["trail"]
    return t


def _summary(t: dict) -> dict:
    return {"id": t["id"], "verdict": t["verdict"]["label"], "key": t["verdict"]["key"], "bucket": t["verdict"]["bucket"],
            "pages": [(s["page"] or {}).get("domain") for s in t["steps"]],
            "via": [(s["page"] or {}).get("via") for s in t["steps"]],
            "changes": [c for s in t["steps"] for c in s.get("changes", [])],
            "retries": sum(len((s.get("read") or {}).get("retries", [])) for s in t["steps"]),
            "unresolved": sum(len((s.get("read") or {}).get("unresolved", [])) for s in t["steps"]),
            "secs": t.get("secs")}


def run_handchecked(workers=4):
    key = json.loads((HERE / "answer_key.json").read_text())

    def one(c):
        try:
            t = _last(trace.check_citation(c["claim"], c["url"], c.get("figure", "")))
            s = _summary(t)
        except Exception as e:
            s = {"error": f"{type(e).__name__}: {e}"[:300], "bucket": "error", "key": "error", "changes": []}
        s["case"] = c["id"]
        s["expected_buckets"] = c["expected_buckets"]
        s["bucket_ok"] = s["bucket"] in c["expected_buckets"]
        if c.get("expect_change"):
            s["change_ok"] = bool(s["changes"])
        return s
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, key))


def run_trakkr(workers=6, limit=None):
    import requests
    d = requests.get(TRAKKR_URL, headers=fetch.HEADERS, timeout=30).json()
    reps = d["repeaters"][:limit] if limit else d["repeaters"]

    def one(r):
        q = f"{r['claim']}: what is the figure? Give one number and cite your source."
        try:
            t = _last(trace.ask(q))
            s = _summary(t)
            s["claude_figure"] = (t.get("claim") or {}).get("figure")
        except Exception as e:
            s = {"error": f"{type(e).__name__}: {e}"[:300], "bucket": "error", "key": "error"}
        s.update(stat=r["id"], claim=r["claim"], trakkr_figure=r["figure"], trakkr_bucket=r["bucket"],
                 agree=s["bucket"] == r["bucket"])
        return s
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, reps))


BASELINE_PROMPT = """Trace this statistic back to its original source: "{claim}"
Follow the citations from page to page. For EACH page on the trail, give its URL and the exact sentence from that
page that states the statistic, copied word for word. Answer as JSON only:
{{"pages": [{{"url": "...", "quote": "..."}}], "original_source": "..."}}"""


def run_baseline(workers=4):
    key = json.loads((HERE / "answer_key.json").read_text())

    def one(c):
        r = llm._create(model=config.ASK_MODEL, max_tokens=2000,
                        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}],
                        messages=[{"role": "user", "content": BASELINE_PROMPT.format(claim=c["claim"])}])
        text = "".join(b.text for b in r.content if b.type == "text")
        m = re.search(r"\{.*\}", text, re.S)
        try:
            pages = json.loads(m.group(0)).get("pages", []) if m else []
        except Exception:
            pages = []
        checked = []
        for p in pages[:5]:
            pg = fetch.fetch_live(p.get("url", "")) if p.get("url", "").startswith("http") else None
            if pg is None or not pg.ok:
                checked.append({"url": p.get("url"), "quote": p.get("quote"), "status": "page did not load"})
                continue
            ok, how = quote_on_page(p.get("quote", ""), pg.text)
            checked.append({"url": p.get("url"), "quote": p.get("quote"), "status": "on page" if ok else "NOT on page"})
        return {"case": c["id"], "pages": checked}
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, key))


def main():
    parts = sys.argv[1:] or ["handchecked", "trakkr", "baseline"]
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for p in parts:
        t = time.time()
        res[p] = {"handchecked": run_handchecked, "trakkr": run_trakkr, "baseline": run_baseline}[p]()
        res[p + "_meta"] = {"secs": round(time.time() - t), "models": {"ask": config.ASK_MODEL, "read": config.READ_MODEL},
                            "run_at": time.strftime("%Y-%m-%d %H:%M %Z")}
        OUT.write_text(json.dumps(res, indent=1, default=str))
        print(f"{p}: done in {res[p + '_meta']['secs']} s", flush=True)


if __name__ == "__main__":
    main()
