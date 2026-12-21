#!/usr/bin/env python3
"""Build JSON snapshots for the hosted MCP Worker.

The Worker reads these from https://biocat.ai/data/hosted/ (same pattern as rems.json and hc-sur.json).
Health Canada NOC live tables are ~49 MB and do not fit Worker memory, so hc-noc.json is required for
health_canada_notices. Other files are optional fallbacks when a live FDA/EMA download fails.

Usage:
  python scripts/build_hosted_snapshots.py --out DIR
"""
from __future__ import annotations
import argparse, json, os
from datetime import date, datetime, timedelta, timezone

def dump(path, dataset, records, **extra):
    body = {"dataset": dataset, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "count": len(records), "records": records, **extra}
    with open(path, "w") as f:
        json.dump(body, f, separators=(",", ":"))
    print(f"{os.path.basename(path)}: {len(records)} records, {os.path.getsize(path)} bytes")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--hc-years", type=int, default=5, help="Health Canada NOC look-back in years for the hosted snapshot")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)

    from hcwatch.core import NOCClient, records as noc_records
    cut = (date.today() - timedelta(days=365 * a.hc_years)).isoformat()
    noc = [r for r in noc_records(NOCClient().tables()) if (r.get("date") or "") >= cut]
    dump(os.path.join(a.out, "hc-noc.json"), "health_canada_notices", noc, window_from=cut,
         caveat="Hosted snapshot of recent Notices of Compliance. Full history is in the local package.")

    from pbwatch.core import PurpleBookClient, licenses
    pb = PurpleBookClient()
    dump(os.path.join(a.out, "purple-book.json"), "purple_book_products", licenses(pb.tables()))

    from odwatch.core import OOPDClient, records as oopd_records
    dump(os.path.join(a.out, "orphan.json"), "orphan_designations", oopd_records(OOPDClient().rows()))

    from emawatch.core import EMAClient, normalize as ema_norm
    dump(os.path.join(a.out, "ema-medicines.json"), "ema_medicines", [ema_norm(r) for r in EMAClient().medicines()])

    from emavarwatch.core import EMAVariationClient, normalize as var_norm
    dump(os.path.join(a.out, "ema-indications.json"), "ema_indication_extensions", [var_norm(r) for r in EMAVariationClient().rows()])

if __name__ == "__main__":
    main()
