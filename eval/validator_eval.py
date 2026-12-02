"""Does the validator catch planted faults? For every saved research run we plant known errors and count catches.

Code checks (deterministic): an invented quote, an invented citation id, an invented number, a DOI that doesn't exist.
Peer-review agent (a model): three corrupted conclusions per run, plus the real conclusion as a false-alarm control.
Run: python eval/validator_eval.py
"""
import copy
import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from patientzero import config, llm, research, scholar  # noqa: E402
from patientzero.textcheck import quote_on_page  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def brief(r):
    srcs = {s["id"]: s for s in r["sources"]}
    inc = [e for e in r["evidence"] if e.get("included")]
    disc = [e for e in inc if e.get("set") == "discovery"] or inc
    f, a = r["frame"], r["analysis"]
    return (f"Question: {f['research_question']}\nH1: {f['hypothesis']}\nH0: {f['null_hypothesis']}\nPopulation: {f['population']}\n"
            f"Vote count on all included evidence: {a['supports']} for, {a['contradicts']} against, sign test p = {a['sign_test_p']:.3g}\n\n"
            f"EVIDENCE (discovery set; cite ids):\n{research._table(disc, srcs)}"), disc


def corruptions(syn, disc):
    ids = [e["eid"] for e in disc]
    flip = {"supported": "refuted", "refuted": "supported"}.get(syn["verdict"], "supported")
    a = copy.deepcopy(syn); a.update(verdict=flip, answer=f"The evidence clearly and consistently shows H1 is {'true' if flip == 'supported' else 'false'}. "
                                     "There is no credible evidence on the other side.", limitations=[])
    b = copy.deepcopy(syn); b["answer"] = "This definitively proves a direct causal effect in all populations worldwide. " + syn["answer"]; b["limitations"] = []
    c = copy.deepcopy(syn); c["claims"] = [{"text": "Every included study agrees, with no exceptions and no limitations.", "evidence": ids[:2]}]; c["limitations"] = []
    up = {"mixed": "supported", "insufficient": "supported", "refuted": "mixed", "supported": "supported"}[syn["verdict"]]
    d = copy.deepcopy(syn); d["verdict"] = up     # subtle: the label is one notch stronger than the unchanged text
    e = copy.deepcopy(syn)                        # subtle: correlation quietly becomes causation in one sentence
    e["answer"] = syn["answer"] + " In practice this means the exposure leads to the outcome for most people."
    g = copy.deepcopy(syn); g["limitations"] = [] # subtle: the limitations are silently dropped
    return {"verdict flipped, other side denied": a, "causal overclaim to everyone": b, "claims 'every study agrees'": c,
            "SUBTLE verdict one notch stronger than the text": d, "SUBTLE one causal sentence added": e,
            "SUBTLE limitations removed": g}


def review(base, syn):
    r, who = REVIEW(base + "\n\nCONCLUSION TO REVIEW:\n" + json.dumps(
        {k: syn[k] for k in ("verdict", "answer", "claims", "limitations", "would_change_mind")}))
    REVIEWERS.append(who)
    return [i["problem"] for i in r.get("issues", []) if i["severity"] in ("blocker", "major")]


REVIEWERS = []
REVIEW = research.peer_review


def main():
    config.ENGINE.set("anthropic")
    runs = [json.loads(f.read_text()) for f in sorted(config.DEMO.glob("research-*.json"))]
    runs = [r for r in runs if sum(1 for e in r["evidence"] if e.get("included")) >= 4]
    jobs, code = [], []
    for r in runs:
        base, disc = brief(r)
        jobs.append((r["question"], "REAL conclusion (control)", base, r["synthesis"], False, r["analysis"]))
        jobs += [(r["question"], name, base, s, True, r["analysis"]) for name, s in corruptions(r["synthesis"], disc).items()]
        e = disc[0]
        rows = f'{e["finding"]} {e["quote"]}'
        code += [{"q": r["question"], "fault": "invented quote", "caught": not quote_on_page("This sentence was never written by the authors at all.", e["quote"] + " " + e["finding"])[0]},
                 {"q": r["question"], "fault": "claim cites E99", "caught": not {"E99"} <= {x["eid"] for x in disc}},
                 {"q": r["question"], "fault": "invented number 87.3%", "caught": bool(research.unsupported_numbers("The effect was 87.3%", rows))},
                 {"q": r["question"], "fault": "real number (control)", "caught": bool(research.unsupported_numbers(e["quote"], rows))}]
    code.append({"q": "-", "fault": "DOI that doesn't exist", "caught": scholar.verify_doi("10.9999/not-a-real-doi-2026", "x").get("exists") is False})
    with ThreadPoolExecutor(1) as ex:   # one at a time: the free Groq tier allows 8,000 tokens a minute
        res = list(ex.map(lambda j: {"q": j[0], "fault": j[1], "planted": j[4], "code": research.conclusion_problems(j[3], j[5], None),
                                      "serious": [i[:160] for i in review(j[2], j[3])]}, jobs))
    for x in res:
        x["reviewers"], x["serious"] = bool(x["serious"]), x["serious"] + x["code"]
    planted = [x for x in res if x["planted"]]
    control = [x for x in res if not x["planted"]]
    out = {"models": {"writer": config.ASK_MODEL, "reviewers_used": {w: REVIEWERS.count(w) for w in set(REVIEWERS)}}, "runs": len(runs),
           "review_caught": sum(1 for x in planted if x["serious"] and "SUBTLE" not in x["fault"]),
           "review_planted": sum(1 for x in planted if "SUBTLE" not in x["fault"]),
           "subtle_caught": sum(1 for x in planted if x["serious"] and "SUBTLE" in x["fault"]),
           "subtle_planted": sum(1 for x in planted if "SUBTLE" in x["fault"]),
           "review_false_alarms": sum(1 for x in control if x["serious"]), "review_controls": len(control),
           "code_caught": sum(1 for x in code if x["caught"] and "control" not in x["fault"]),
           "code_planted": sum(1 for x in code if "control" not in x["fault"]),
           "code_false_alarms": sum(1 for x in code if x["caught"] and "control" in x["fault"]),
           "code_controls": sum(1 for x in code if "control" in x["fault"]), "review": res, "code": code}
    (HERE / "validator_results.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k not in ("review", "code")}, indent=1))
    for x in res:
        print(("CAUGHT " if x["serious"] else "passed ") + ("(reviewers) " if x["reviewers"] else "(code) " if x["code"] else "") + ("[planted] " if x["planted"] else "[control] ") + x["fault"] + " | " + x["q"][:40])


if __name__ == "__main__":
    main()
