"""pmawatch CLI: FDA Class III device & companion diagnostic PMAs (openFDA device/pma; public domain)."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from fdawatch.client import OpenFDAClient
from .core import CAVEAT, DATE_BY, SOURCE, run_watch, search, store


def _q(p, watch=False):
    p.add_argument("--applicant", nargs="+", help="applicant / company name (e.g. 'Foundation Medicine')")
    p.add_argument("--device", nargs="+", help="trade name, generic name or approval statement term (e.g. Oncomine)")
    p.add_argument("--pma", nargs="+", dest="pma_number", help="PMA number (e.g. P260014 or P190032S031)")
    p.add_argument("--committee", nargs="+", help="advisory committee code or name (e.g. PA, Pathology, Cardiovascular)")
    p.add_argument("--decision", nargs="+", dest="decision_code", help="decision code (e.g. APPR, DENY, WTDR)")
    p.add_argument("--supplement-type", nargs="+", help="exact supplement track (e.g. 'Panel Track')")
    p.add_argument("--originals-only", action="store_true", help="original PMAs only (exclude supplements)")
    p.add_argument("--all-supplements", action="store_true", dest="include_all_supplements",
                   help="include all supplement tracks (default: original PMAs + Panel-Track supplements)")
    p.add_argument("--expedited", action="store_true", dest="expedited_only", help="expedited / breakthrough review only")
    p.add_argument("--since", help="date from YYYY-MM-DD"); p.add_argument("--until", help="date up to YYYY-MM-DD")
    p.add_argument("--days", type=int, help="only the last N days")
    p.add_argument("--date-by", choices=DATE_BY, default="decision", help="date to filter and sort on (default: decision)")
    p.add_argument("--keyword", help="substring in device name, applicant, committee or approval statement (local filter)")
    p.add_argument("--exclude", nargs="+", help="drop rows mentioning these terms")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(applicant=a.applicant, device=a.device, pma_number=a.pma_number, committee=a.committee,
                decision_code=a.decision_code, supplement_type=a.supplement_type, originals_only=a.originals_only,
                include_all_supplements=a.include_all_supplements, expedited_only=a.expedited_only,
                since=a.since, until=a.until, recent_days=a.days, date_by=a.date_by,
                keyword=a.keyword, exclude=a.exclude)


def main(argv=None):
    p = argparse.ArgumentParser("pmawatch", description="FDA Class III device & companion diagnostic PMAs (openFDA). Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="FDA device PMAs, newest first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new PMAs, decision/track changes)")
    w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    if a.cmd == "watch":
        info = run_watch(OpenFDAClient(), store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} pmas={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed FDA device PMAs: {a.name}")
        for r in info["changes_detail"]: print(f"  {r['kind']:24} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:90]}")
        print(f"Source: {SOURCE}")
        return
    rows = search(OpenFDAClient(), max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        pid = f"{r['pma_number']}{r['supplement_number'] or ''}"
        track = "Original" if r["is_original"] else (r["supplement_type"] or "Supplement")
        print(f"{r['decision_date'] or '?':10} {pid:12} {(r['decision_code'] or ''):5} {track[:14]:14} "
              f"{(r['applicant'] or '')[:28]:28} {(r['trade_name'] or r['generic_name'] or '')[:50]}")
    print(f"{len(rows)} PMAs. {CAVEAT} Source: {SOURCE}")


if __name__ == "__main__":
    main()
