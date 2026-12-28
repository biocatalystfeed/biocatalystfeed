"""haswatch CLI: French HAS Transparency Commission drug evaluations, SMR / ASMR (data.gouv.fr CSVs; CRPA reuse)."""
from __future__ import annotations
import argparse, json
from biowatch import digest
from .core import ASMR_VALUES, CAVEAT, HasClient, run_watch, search, source_line, store


def _q(p, watch=False):
    p.add_argument("--product", nargs="+", help="product name or INN in the product / opinion text (e.g. YEYTUO, lenacapavir)")
    p.add_argument("--dossier", nargs="+", help="HAS dossier code (e.g. CT-21874)")
    p.add_argument("--asmr", nargs="+", type=str.upper, choices=ASMR_VALUES, help="ASMR level(s): I II III IV V")
    p.add_argument("--added-value", action="store_true", dest="added_value_only", help="only opinions with a best ASMR of I-IV")
    p.add_argument("--smr", nargs="+", help="SMR value (e.g. Important, Insuffisant)")
    p.add_argument("--insufficient", action="store_true", dest="insufficient_only",
                   help="only opinions with at least one SMR Insuffisant (unfavourable to reimbursement)")
    p.add_argument("--motif", nargs="+", help="request type (e.g. Inscription, Extension)")
    p.add_argument("--since", help="opinion date from YYYY-MM-DD"); p.add_argument("--until", help="opinion date up to YYYY-MM-DD")
    p.add_argument("--days", type=int, help="only opinions of the last N days")
    p.add_argument("--keyword", help="any word in product, dossier, request type or opinion text")
    p.add_argument("--exclude", nargs="+", help="drop rows mentioning these terms")
    if not watch: p.add_argument("--max", type=int, default=50); p.add_argument("--json", action="store_true")


def _kw(a):
    return dict(product=a.product, dossier=a.dossier, asmr=a.asmr, added_value_only=a.added_value_only, smr=a.smr,
                insufficient_only=a.insufficient_only, motif=a.motif, since=a.since, until=a.until, recent_days=a.days,
                keyword=a.keyword, exclude=a.exclude)


def main(argv=None):
    p = argparse.ArgumentParser("haswatch", description="French HAS drug evaluations (SMR / ASMR). Source: " + source_line(None))
    p.add_argument("--db", default="biowatch.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="HAS SMR / ASMR opinions, newest first"); _q(s)
    w = sub.add_parser("watch", help="snapshot and diff vs the previous run (new opinions, rating changes)")
    w.add_argument("--name", required=True); _q(w, watch=True); digest.add_args(w)
    c = sub.add_parser("changes"); c.add_argument("--name"); c.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "changes":
        for r in store(a.db).changes(watch=a.name, since=a.since): print(json.dumps(r, ensure_ascii=False))
        return
    cl = HasClient()
    if a.cmd == "watch":
        info = run_watch(cl, store(a.db), a.name, **_kw(a))
        print(f"watch={a.name} run={info['run_id']} opinions={info['records']} changes={info['changes']}{' (baseline)' if info['baseline'] else ''}")
        digest.emit(a, info["changes_detail"], f"BioCatalystFeed French HAS evaluations: {a.name}")
        for r in info["changes_detail"]: print(f"  {r['kind']:24} {r['old'] or ''} -> {r['new'] or ''}  {r['title'][:90]}")
        print(f"Source: {source_line(cl.tables().get('updated'))}")
        return
    rows = search(cl, max_records=a.max, **_kw(a))
    if a.json: print(json.dumps(rows, indent=1, ensure_ascii=False)); return
    for r in rows:
        print(f"{r['opinion_date'] or '?':10} {r['dossier']:9} ASMR {'/'.join(r['asmr']) or '-':5} "
              f"SMR {'/'.join(r['smr'])[:22]:22} {(r['motif'] or '')[:24]:24} {(r['product'] or '')[:48]}")
    print(f"{len(rows)} opinions. {CAVEAT} Source: {source_line(cl.tables().get('updated'))}")


if __name__ == "__main__":
    main()
