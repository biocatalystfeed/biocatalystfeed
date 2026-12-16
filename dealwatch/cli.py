"""dealwatch CLI: licensing and collaboration deal terms from SEC EDGAR 8-K Item 1.01 filings of biotech and pharma issuers."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from .core import LABEL, SOURCE, DealClient, run_watch, search, store


def _q(p, watch=False):
    p.add_argument("--company", help="issuer ticker, CIK or name")
    p.add_argument("--partner", help="counterparty name (substring)")
    p.add_argument("--keyword", help="word or phrase in the company, partner or Item 1.01 text (e.g. a drug or target)")
    p.add_argument("--since", help="filed from YYYY-MM-DD"); p.add_argument("--until", help="filed up to YYYY-MM-DD")
    p.add_argument("--days", type=int, help="only filings from the last N days (default 90)")
    p.add_argument("--with-terms", action="store_true", help="only deals where an upfront, milestone or royalty term was found")
    p.add_argument("--max-docs", type=int, default=40, help="maximum 8-K documents to download (default 40)")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(company=a.company, partner=a.partner, keyword=a.keyword, since=a.since, until=a.until, recent_days=a.days,
                with_terms_only=a.with_terms, max_docs=a.max_docs)


def main(argv=None):
    p = argparse.ArgumentParser("dealwatch", description="Licensing / collaboration deal terms from biotech and pharma 8-Ks (Item 1.01). Source: " + SOURCE)
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="deals, newest filing first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new deals)"); w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r))
        return
    if a.cmd == "watch":
        info = run_watch(DealClient(), store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} deals={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed licensing deals: {a.name}")
        for r in info["changes_detail"]: print(f"  {r['kind']:12} {r['title'][:110]}")
        print(f"{LABEL} Source: {SOURCE}")
        return
    rows = search(DealClient(), max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1)); return
    for r in rows:
        print(r["title"])
        print(f"    partner: {r['partner'] or 'not found'}")
        for k in ("upfront", "equity_upfront", "milestones", "royalties", "profit_or_cost_sharing"):
            for x in r[k][:3]: print(f"    {k}: {x['text'][:220]}")
        print(f"    {r['url']}")
    print(f"{len(rows)} deals. {LABEL} Source: {SOURCE}")


if __name__ == "__main__":
    main()
