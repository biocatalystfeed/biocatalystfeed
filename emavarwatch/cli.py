"""emavarwatch CLI: EMA extensions of indication (CHMP opinions on, and withdrawals of, applications to change a centrally
authorised medicine). Output acknowledges EMA as the source, as EMA's reuse terms require."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from .core import CAVEAT, OUTCOMES, SOURCE, EMAVariationClient, run_watch, search, store


def _q(p, watch=False):
    p.add_argument("--holder", nargs="+", help="marketing-authorisation holder (substring, e.g. 'AstraZeneca')")
    p.add_argument("--drug", nargs="+", help="medicine name, INN or active substance (substring)")
    p.add_argument("--keyword", help="word/phrase in names, therapeutic area or holder (e.g. 'lupus')")
    p.add_argument("--outcome", nargs="+", choices=OUTCOMES, type=str.lower,
                   help="positive / negative CHMP opinion, or withdrawn application")
    p.add_argument("--category", default="Human", help="Human (default) or Veterinary; '' for both")
    p.add_argument("--since", help="event date (opinion or withdrawal) from YYYY-MM-DD"); p.add_argument("--until")
    p.add_argument("--days", type=int, help="only the last N days")
    p.add_argument("--orphan", action="store_true", help="only medicines with an EU orphan designation")
    p.add_argument("--exclude", nargs="+", metavar="TERM", help="drop rows mentioning these terms")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(holder=a.holder, drug=a.drug, keyword=a.keyword, outcome=a.outcome, category=a.category or None,
                since=a.since, until=a.until, recent_days=a.days, orphan=a.orphan, exclude=a.exclude)


def main(argv=None):
    p = argparse.ArgumentParser("emavarwatch", description="EMA extensions of indication: CHMP opinions on, and withdrawals "
                                "of, applications to change an EU marketing authorisation. Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="opinions and withdrawn applications, newest first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new opinions and withdrawals)")
    w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    cl = EMAVariationClient()
    if a.cmd == "watch":
        info = run_watch(cl, store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} records={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed EMA extensions of indication: {a.name} (source: {SOURCE})")
        for r in info["changes_detail"]: print(f"  {r['kind']:22} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:90]}  {r['url'] or ''}")
        print(f"Source: {SOURCE}")
        return
    rows = search(cl, max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        fl = "".join(ch for ch, f in (("O", "orphan_medicine"), ("P", "prime_priority_medicine"), ("C", "conditional_approval")) if r.get(f))
        print(f"{r['date'] or '':10} {(r['outcome'] or '')[:9]:9} {fl:3} {(r['name'] or '')[:22]:22} {(r['inn'] or '')[:26]:26} "
              f"{(r['holder'] or '')[:30]:30} {(r['therapeutic_area'] or '')[:30]:30} {r['url'] or ''}")
    print(f"{len(rows)} procedures (O=orphan P=PRIME C=conditional). {CAVEAT}\nSource: {SOURCE}")


if __name__ == "__main__":
    main()
