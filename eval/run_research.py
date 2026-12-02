"""Run the research agent end to end and print a summary. Usage: python eval/run_research.py "question" [data.csv]"""
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from patientzero import research  # noqa: E402

q = sys.argv[1]
csv_text = pathlib.Path(sys.argv[2]).read_text() if len(sys.argv) > 2 else None
last = ""
for ev in research.research(q, csv_text, int(os.getenv("PZ_REPLICAS", "1"))):
    if ev["msg"] != last:
        print(f'[{ev["run"]["stages"][-1]["t"] if ev["run"]["stages"] else 0:>6}s] {ev["msg"]}', flush=True)
        last = ev["msg"]
r = ev["run"]
print(json.dumps({"id": r["id"], "secs": r.get("secs"), "calls": r.get("model_calls"), "verdict": (r["synthesis"] or {}).get("verdict"),
                  "grade": r["grade"], "analysis": r["analysis"], "report": r["report"] and {k: v for k, v in r["report"].items() if k != "references"},
                  "tools_on": [t["key"] for t in r["tools"] if t["on"]],
                  "flags": [(v["stage"], v["check"], v["detail"][:90]) for v in r["validator"] if not v["ok"]]}, indent=1))
