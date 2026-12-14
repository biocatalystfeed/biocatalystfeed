"""remswatch CLI: FDA Risk Evaluation and Mitigation Strategies (REMS@FDA CSV files; public domain U.S. government data)."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from .core import CAVEAT, DATE_BY, ELEMENTS, SOURCE, STATES, RemsClient, run_watch, search, store


def _q(p, watch=False):
    p.add_argument("--product", nargs="+", help="REMS, trade or active-ingredient name (e.g. mavacamten)")
    p.add_argument("--application", nargs="+", help="NDA / BLA / ANDA number (e.g. 214325)")
    p.add_argument("--state", nargs="+", choices=STATES, type=str.lower,
                   help="active, inactive, released (FDA removed the REMS)")
    p.add_argument("--element", nargs="+", choices=sorted(ELEMENTS.values()), type=str.lower,
                   help="REMS elements in the current version (e.g. etasu, patient_enrollment)")
    p.add_argument("--shared-system", dest="shared_system", action="store_true", default=None, help="only shared-system REMS")
    p.add_argument("--since", help="date from YYYY-MM-DD"); p.add_argument("--until", help="date up to YYYY-MM-DD")
    p.add_argument("--days", type=int, help="only the last N days")
    p.add_argument("--date-by", choices=DATE_BY, default="any",
                   help="which date --since/--until/--days filter and sort on (default: latest event)")
    p.add_argument("--keyword", help="any word in product, application or REMS goals")
    p.add_argument("--exclude", nargs="+", help="drop rows mentioning these terms")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(product=a.product, application=a.application, state=a.state, element=a.element, shared_system=a.shared_system,
                since=a.since, until=a.until, recent_days=a.days, date_by=a.date_by, keyword=a.keyword, exclude=a.exclude)


def main(argv=None):
    p = argparse.ArgumentParser("remswatch", description="FDA Risk Evaluation and Mitigation Strategies (REMS). Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="REMS programs, newest event first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new REMS, modifications, releases)")
    w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    cl = RemsClient()
    if a.cmd == "watch":
        info = run_watch(cl, store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} rems={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed FDA REMS: {a.name}")
        for r in info["changes_detail"]: print(f"  {r['kind']:24} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:90]}")
        print(f"Source: {SOURCE}")
        return
    rows = search(cl, max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        print(f"{r['date'] or '?':10} {r['state']:9} {r['name'][:34]:34} {','.join(r['applications'])[:28]:28} {','.join(r['elements'])[:50]}")
    print(f"{len(rows)} rows. {CAVEAT} Source: {SOURCE}")


if __name__ == "__main__":
    main()
