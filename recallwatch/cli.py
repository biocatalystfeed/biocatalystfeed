"""recallwatch CLI: FDA drug recalls (openFDA drug enforcement reports; public domain U.S. government data)."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from fdawatch.client import OpenFDAClient
from .core import CAVEAT, CLASSES, DATE_BY, SOURCE, STATUSES, run_watch, search, store


def _q(p, watch=False):
    p.add_argument("--firm", nargs="+", help="recalling firm or labeler (phrase, e.g. 'Pfizer')")
    p.add_argument("--drug", nargs="+", help="brand, generic or substance name (phrase, e.g. semaglutide)")
    p.add_argument("--application", nargs="+", help="NDA / ANDA / BLA number (e.g. 'NDA 021402' or 021402)")
    p.add_argument("--classification", nargs="+", help="Class I, Class II, Class III or 1 / 2 / 3 (Class I = most serious)")
    p.add_argument("--status", nargs="+", choices=STATUSES, help="recall status")
    p.add_argument("--rx-only", dest="rx_only", action="store_true", help="only products openFDA maps to human prescription drugs")
    p.add_argument("--since", help="date from YYYY-MM-DD"); p.add_argument("--until", help="date up to YYYY-MM-DD")
    p.add_argument("--days", type=int, help="only the last N days")
    p.add_argument("--date-by", choices=DATE_BY, default="report", help="which date to filter and sort on (default: report)")
    p.add_argument("--keyword", help="any word in product, reason or firm (local filter)")
    p.add_argument("--exclude", nargs="+", help="drop rows mentioning these terms")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(firm=a.firm, drug=a.drug, application=a.application, classification=a.classification, status=a.status,
                rx_only=a.rx_only, since=a.since, until=a.until, recent_days=a.days, date_by=a.date_by,
                keyword=a.keyword, exclude=a.exclude)


def main(argv=None):
    p = argparse.ArgumentParser("recallwatch", description="FDA drug recalls (openFDA enforcement reports). Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="drug recalls, newest first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new recalls, reclassification, status changes)")
    w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    if a.cmd == "watch":
        info = run_watch(OpenFDAClient(), store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} recalls={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed FDA drug recalls: {a.name}")
        for r in info["changes_detail"]: print(f"  {r['kind']:24} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:90]}")
        print(f"Source: {SOURCE}")
        return
    rows = search(OpenFDAClient(), max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        print(f"{r['report_date'] or '?':10} {(r['classification'] or ''):18} {(r['status'] or ''):10} {(r['recall_number'] or 'N/A'):12} "
              f"{(r['recalling_firm'] or '')[:30]:30} {(r['product'] or '')[:60]}")
    print(f"{len(rows)} recalls. {CAVEAT} Source: {SOURCE}")


if __name__ == "__main__":
    main()
