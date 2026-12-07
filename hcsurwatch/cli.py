"""hcsurwatch CLI: Health Canada Submissions Under Review (SUR): drug submissions accepted into review in Canada and how
completed ones ended. Output carries the Open Government Licence - Canada attribution."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from .core import CAVEAT, OUTCOMES, SOURCE, STAGES, SUBMISSIONS, SURClient, run_watch, search, store


def _q(p, watch=False):
    p.add_argument("--company", nargs="+", help="company name (substring, e.g. 'BridgeBio')")
    p.add_argument("--ingredient", nargs="+", help="medicinal ingredient (substring, e.g. 'acoramidis')")
    p.add_argument("--keyword", help="word/phrase in ingredient, company, therapeutic area or outcome")
    p.add_argument("--stage", nargs="+", choices=STAGES, type=str.lower, help="under_review and/or completed (default both)")
    p.add_argument("--submission", nargs="+", choices=SUBMISSIONS, type=str.upper, help="NDS (new drug) and/or SNDS (supplement)")
    p.add_argument("--outcome", nargs="+", choices=OUTCOMES, type=str.lower,
                   help="completed only: approved (NOC, NOC/c, interim order), cancelled (by sponsor), negative (NON/NOD-withdrawal)")
    p.add_argument("--nas", action="store_true", help="only new active substances")
    p.add_argument("--priority", action="store_true", help="only submissions under the Priority Review Policy")
    p.add_argument("--since", help="concluded date (completed) or accepted month (under review) from YYYY-MM-DD"); p.add_argument("--until")
    p.add_argument("--days", type=int, help="only the last N days")
    p.add_argument("--exclude", nargs="+", metavar="TERM", help="drop rows mentioning these terms")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(company=a.company, ingredient=a.ingredient, keyword=a.keyword, stage=a.stage, submission=a.submission,
                outcome=a.outcome, new_active_substance=a.nas, priority=a.priority, since=a.since, until=a.until,
                recent_days=a.days, exclude=a.exclude)


def main(argv=None):
    p = argparse.ArgumentParser("hcsurwatch", description="Health Canada Submissions Under Review (SUR): new drug submissions "
                                "and supplements accepted into review, and outcomes of completed ones. Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="submissions under review and completed, newest first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (newly accepted / newly completed submissions)")
    w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    cl = SURClient()
    if a.cmd == "watch":
        info = run_watch(cl, store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} records={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed Health Canada submissions under review: {a.name} (source: {SOURCE})")
        for r in info["changes_detail"]: print(f"  {r['kind']:18} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:100]}  {r['url'] or ''}")
        print(f"Source: {SOURCE}")
        return
    rows = search(cl, max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        fl = "".join(ch for ch, f in (("N", "new_active_substance"), ("P", "priority"), ("C", "noc_c"), ("B", "biosimilar")) if r.get(f))
        state = "review" if r["stage"] == "under_review" else (r["outcome"] or "done")
        print(f"{r['date'] or '':10} {r['submission']:4} {state[:9]:9} {fl:4} {(r['ingredients'] or '')[:30]:30} "
              f"{(r['company'] or '')[:32]:32} {(r['therapeutic_area'] or '')[:28]:28} {r['control_number'] or ''}")
    ver = next((r["list_version"] for r in rows if r.get("list_version")), None)
    print(f"{len(rows)} submissions (N=new active substance P=priority C=NOC/c B=biosimilar; list version {ver or 'n/a'}). {CAVEAT}\nSource: {SOURCE}")


if __name__ == "__main__":
    main()
