"""faerswatch CLI: aggregate FAERS counts from openFDA (no individual reports)."""
from __future__ import annotations
import argparse, json
from fdawatch.client import OpenFDAClient
from .core import CAVEAT, SOURCE, summary


def main(argv=None):
    p = argparse.ArgumentParser("faerswatch", description="FDA FAERS aggregate adverse-event counts (openFDA). Source: " + SOURCE)
    p.add_argument("--drug", required=True, help="brand or generic / substance name (e.g. semaglutide, Ozempic)")
    p.add_argument("--since", help="received date from YYYY-MM-DD")
    p.add_argument("--until", help="received date to YYYY-MM-DD")
    p.add_argument("--days", type=int, help="only reports received in the last N days")
    p.add_argument("--top", type=int, default=10, help="number of top MedDRA reaction terms (1-25)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    rec = summary(OpenFDAClient(), a.drug, since=a.since, until=a.until, recent_days=a.days, top=a.top)
    if a.json:
        print(json.dumps(rec, indent=1)); return
    print(rec["title"])
    for r in rec["top_reactions"]:
        print(f"  {r['count']:8}  {r['term']}")
    print(f"{CAVEAT} Source: {SOURCE}")
    print(rec["url"])


if __name__ == "__main__":
    main()
