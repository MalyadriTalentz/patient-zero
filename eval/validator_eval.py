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
    return {"verdict flipped, other side denied": a, "causal overclaim to everyone": b, "claims 'every study agrees'": c}


def review(base, syn):
    r = llm._forced(config.ASK_MODEL, research.REVIEW_SYS, [{"role": "user", "content": base + "\n\nCONCLUSION TO REVIEW:\n" + json.dumps(
        {k: syn[k] for k in ("verdict", "answer", "claims", "limitations", "would_change_mind")})}], research.REVIEW_TOOL, 1200)
    return [i for i in r.get("issues", []) if i["severity"] in ("blocker", "major")]


def main():
    config.ENGINE.set("anthropic")
    runs = [json.loads(f.read_text()) for f in sorted(config.DEMO.glob("research-*.json"))]
    runs = [r for r in runs if sum(1 for e in r["evidence"] if e.get("included")) >= 4]
    jobs, code = [], []
    for r in runs:
        base, disc = brief(r)
        jobs.append((r["question"], "REAL conclusion (control)", base, r["synthesis"], False))
        jobs += [(r["question"], name, base, s, True) for name, s in corruptions(r["synthesis"], disc).items()]
        e = disc[0]
        rows = f'{e["finding"]} {e["quote"]}'
        code += [{"q": r["question"], "fault": "invented quote", "caught": not quote_on_page("This sentence was never written by the authors at all.", e["quote"] + " " + e["finding"])[0]},
                 {"q": r["question"], "fault": "claim cites E99", "caught": not {"E99"} <= {x["eid"] for x in disc}},
                 {"q": r["question"], "fault": "invented number 87.3%", "caught": bool(research.unsupported_numbers("The effect was 87.3%", rows))},
                 {"q": r["question"], "fault": "real number (control)", "caught": bool(research.unsupported_numbers(e["quote"], rows))}]
    code.append({"q": "-", "fault": "DOI that doesn't exist", "caught": scholar.verify_doi("10.9999/not-a-real-doi-2026", "x").get("exists") is False})
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda j: {"q": j[0], "fault": j[1], "planted": j[4], "serious": [i["problem"][:160] for i in review(j[2], j[3])]}, jobs))
    planted = [x for x in res if x["planted"]]
    control = [x for x in res if not x["planted"]]
    out = {"models": {"writer": config.ASK_MODEL, "reviewer": config.ASK_MODEL}, "runs": len(runs),
           "review_caught": sum(1 for x in planted if x["serious"]), "review_planted": len(planted),
           "review_false_alarms": sum(1 for x in control if x["serious"]), "review_controls": len(control),
           "code_caught": sum(1 for x in code if x["caught"] and "control" not in x["fault"]),
           "code_planted": sum(1 for x in code if "control" not in x["fault"]),
           "code_false_alarms": sum(1 for x in code if x["caught"] and "control" in x["fault"]),
           "code_controls": sum(1 for x in code if "control" in x["fault"]), "review": res, "code": code}
    (HERE / "validator_results.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k not in ("review", "code")}, indent=1))
    for x in res:
        print(("CAUGHT " if x["serious"] else "passed ") + ("[planted] " if x["planted"] else "[control] ") + x["fault"] + " | " + x["q"][:40])


if __name__ == "__main__":
    main()
