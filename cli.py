"""Command line: python cli.py ask "QUESTION"   or   python cli.py check "CLAIM" URL"""
import argparse
import json
import sys

from patientzero import trace


def main():
    ap = argparse.ArgumentParser(description="Patient Zero: trace a statistic back toward its source.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="ask Claude a question, then trace the source it cites")
    a.add_argument("question")
    c = sub.add_parser("check", help="trace a claim from the page that cites it")
    c.add_argument("claim")
    c.add_argument("url")
    c.add_argument("--figure", default="")
    for p in (a, c):
        p.add_argument("--cache", action="store_true", help="reuse saved copies of pages")
        p.add_argument("--json", action="store_true", help="print the full trail as JSON")
    args = ap.parse_args()
    gen = trace.ask(args.question, use_cache=args.cache) if args.cmd == "ask" else \
        trace.check_citation(args.claim, args.url, args.figure, use_cache=args.cache)
    trail = None
    for ev in gen:
        trail = ev["trail"]
        print(("  · " if ev["kind"] == "status" else "  ✓ " if ev["kind"] == "step" else "\n▶ ") + ev["msg"],
              file=sys.stderr, flush=True)
    for s in trail["steps"]:
        pg = s["page"] or {}
        print(f"\n[{s['n']}] {pg.get('domain', s['url'])}  via {pg.get('via', '?')}  ({s['reached_by'].get('how')})")
        if s["quote"]:
            print(f"    \"{s['quote'][:240]}\"")
        if s.get("closest_quote"):
            print(f"    closest: \"{s['closest_quote'][:240]}\"")
        print("    checks:", {k: v for k, v in s["checks"].items()})
        for ch in s["changes"]:
            print(f"    CHANGED ({ch['kind']}): source says \"{ch['source_words']}\"; the page citing it says \"{ch['repeater_words']}\"")
        if s["link_url"]:
            print("    → follows", s["link_url"])
    print(f"\nVERDICT: {trail['verdict']['label']}   [{trail.get('secs')} s, {trail.get('model_calls')} model calls]")
    print(f"saved: runs/{trail['id']}.json")
    if args.json:
        print(json.dumps(trail, indent=1, default=str))


if __name__ == "__main__":
    main()
