"""labelwatch CLI: selected FDA SPL label sections from openFDA, with DailyMed links."""
from __future__ import annotations
import argparse, json
from fdawatch.client import OpenFDAClient
from .core import CAVEAT, SOURCE, search


def main(argv=None):
    p = argparse.ArgumentParser("labelwatch", description="FDA SPL drug-label sections (openFDA). Source: " + SOURCE)
    p.add_argument("--drug", help="brand, generic or substance name (e.g. Ozempic, semaglutide)")
    p.add_argument("--application", help="NDA / ANDA / BLA number")
    p.add_argument("--set-id", dest="set_id", help="DailyMed SPL set id")
    p.add_argument("--max", type=int, default=3)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    rows = search(OpenFDAClient(), drug=a.drug, application=a.application, set_id=a.set_id, max_records=a.max)
    if a.json:
        print(json.dumps(rows, indent=1)); return
    for r in rows:
        print(f"{r['effective_time'] or '?':10} {(r['brand_name'] or r['generic_name'] or r['set_id'] or '')[:40]:40} {r['url']}")
        for k, v in (r.get("sections") or {}).items():
            print(f"  {k}: {v[:160]}")
    print(f"{len(rows)} labels. {CAVEAT} Source: {SOURCE}")


if __name__ == "__main__":
    main()
