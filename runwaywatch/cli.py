"""runwaywatch CLI: company cash runway ESTIMATE from SEC EDGAR XBRL financial data (public U.S. government data)."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from .core import CAVEAT, SOURCE, RunwayClient, run_watch, search, store


def _m(v): return "n/a" if v is None else f"{v / 1e6:,.1f}M"


def main(argv=None):
    p = argparse.ArgumentParser("runwaywatch", description="Company cash runway ESTIMATE from SEC XBRL filings (cash, quarterly operating cash burn). Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="cash, quarterly operating cash burn and estimated runway per company")
    s.add_argument("companies", nargs="+", help="tickers, CIKs or company names (e.g. VKTX 'Viking Therapeutics')")
    s.add_argument("--quarters", type=int, default=4, help="quarters averaged for the burn (1-8, default 4)")
    s.add_argument("--json", action="store_true")
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new balance sheet, burn or runway changes)")
    w.add_argument("--name", required=True); w.add_argument("companies", nargs="+"); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    if a.cmd == "watch":
        info = run_watch(RunwayClient(), store(a.db), a.name, a.companies)
        print(f"watch={a.name} run={info['run_id']} companies={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed cash runway estimates: {a.name}")
        for r in info["changes_detail"]: print(f"  {r['kind']:28} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:90]}")
        print(f"{CAVEAT} Source: {SOURCE}")
        return
    rows = search(RunwayClient(), a.companies, max_quarters=a.quarters)
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        if "error" in r: print(f"{r['company']}: {r['error']}"); continue
        print(f"{(r['ticker'] or '-'):8} {(r['company'] or '')[:34]:34} cash+STI {_m(r['liquidity']):>10} as of {r['cash_as_of'] or '?':10} "
              f"avg qtr burn {_m(r['avg_quarterly_burn']):>9}  est. runway {r['runway_months_estimate'] if r['runway_months_estimate'] is not None else 'n/a'} mo"
              f"  ({r['status']})")
        for n in r["notes"]: print(f"         note: {n}")
    print(f"ESTIMATES. {CAVEAT} Source: {SOURCE}")


if __name__ == "__main__":
    main()
