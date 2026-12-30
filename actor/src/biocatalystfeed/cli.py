"""`biocatalystfeed` / `bcf` umbrella CLI: dispatches to the per-source tools (old commands still work as aliases)."""
from __future__ import annotations
import importlib, os, sys
from . import __version__, DISCLAIMER

TOOLS = {"trials": "trialwatch.cli", "fda": "fdawatch.cli", "grants": "grantwatch.cli", "papers": "paperwatch.cli",
         "sec": "secwatch.cli", "ema": "emawatch.cli", "adcom": "adcomwatch.cli", "crl": "crlwatch.cli", "orange-book": "obwatch.cli", "health-canada": "hcwatch.cli", "purple-book": "pbwatch.cli", "orphan": "odwatch.cli", "ema-indications": "emavarwatch.cli", "health-canada-review": "hcsurwatch.cli", "rems": "remswatch.cli", "recalls": "recallwatch.cli", "pma": "pmawatch.cli", "has": "haswatch.cli", "faers": "faerswatch.cli", "drug-label": "labelwatch.cli", "runway": "runwaywatch.cli", "deals": "dealwatch.cli", "fda-decisions": "decisionwatch.cli", "readouts": "readoutwatch.cli", "mcp": "trialwatch.mcp_server"}
ALIASES = {"trialwatch": "trials", "fdawatch": "fda", "grantwatch": "grants", "paperwatch": "papers", "secwatch": "sec", "emawatch": "ema", "adcomwatch": "adcom", "crlwatch": "crl", "obwatch": "orange-book", "ob": "orange-book", "hcwatch": "health-canada", "hc": "health-canada", "hc-noc": "health-canada", "noc": "health-canada", "pbwatch": "purple-book", "pb": "purple-book", "odwatch": "orphan", "oopd": "orphan", "orphan-drugs": "orphan", "emavarwatch": "ema-indications", "ema-variations": "ema-indications", "ema-ext": "ema-indications", "hcsurwatch": "health-canada-review", "hc-review": "health-canada-review", "hc-sur": "health-canada-review", "sur": "health-canada-review", "remswatch": "rems", "rems-fda": "rems", "recallwatch": "recalls", "recall": "recalls", "fda-recalls": "recalls", "pmawatch": "pma", "device-pma": "pma", "fda-pma": "pma", "haswatch": "has", "has-smr": "has", "france-has": "has", "faerswatch": "faers", "fda-faers": "faers", "adverse-events": "faers", "labelwatch": "drug-label", "spl": "drug-label", "fda-label": "drug-label", "runwaywatch": "runway", "cash-runway": "runway", "dealwatch": "deals", "licensing-deals": "deals", "8k-deals": "deals", "decisions": "fda-decisions", "pdufa": "fda-decisions", "readoutwatch": "readouts",
           "profile": "fda"}

USAGE = f"""BioCatalystFeed {__version__}
usage: biocatalystfeed <tool> [args...]     (short: bcf)

tools:
  trials   ClinicalTrials.gov search / watch / pipeline      (= trialwatch)
  fda      openFDA approvals, labels, company profiles       (= fdawatch)
  grants   NIH RePORTER grants                               (= grantwatch)
  papers   PubMed + Europe PMC + bioRxiv/medRxiv             (= paperwatch)
  sec      SEC EDGAR 8-K PDUFA mentions (UNVERIFIED)         (= secwatch)
  ema      EMA (EU) opinions, authorisations, withdrawals     (= emawatch)
  adcom    FDA advisory committee meetings (Federal Register) (= adcomwatch)
  crl      FDA complete response letters (openFDA)           (= crlwatch)
  orange-book  FDA Orange Book patent/exclusivity expiries, LOE dates  (= obwatch, ob)
  health-canada  Health Canada Notices of Compliance (approvals)   (= hcwatch, hc, noc)
  purple-book    FDA Purple Book biologics: BLAs, biosimilars, interchangeables, exclusivity  (= pbwatch, pb)
  orphan         FDA orphan drug designations + approvals, orphan exclusivity  (= odwatch, oopd)
  ema-indications  EMA (EU) extensions of indication: CHMP opinions + withdrawn applications  (= emavarwatch, ema-variations)
  health-canada-review  Health Canada submissions under review + outcomes (accepted, cancelled, NOC)  (= hcsurwatch, hc-review, sur)
  rems           FDA REMS (risk programs): new REMS, modifications, releases (= remswatch)
  recalls        FDA drug recalls (openFDA enforcement): Class I/II/III, firm, reason, status (= recallwatch)
  pma            FDA Class III device & companion diagnostic PMAs (openFDA) (= pmawatch, device-pma)
  has            French HAS drug evaluations: SMR / ASMR opinions (data.gouv.fr) (= haswatch, has-smr)
  faers          FDA FAERS aggregate adverse-event counts (openFDA; no individual reports) (= faerswatch)
  drug-label     FDA SPL label sections (openFDA) with DailyMed link (= labelwatch, spl)
  runway         company cash runway ESTIMATE from SEC XBRL: cash, quarterly burn, months (= runwaywatch)
  deals          licensing / collaboration deal terms from biotech and pharma 8-Ks, Item 1.01 (= dealwatch)
  fda-decisions  FDA decision calendar + watch: PDUFA dates (8-K), AdComs, approvals, CRLs
  readouts       Trial readout calendar (primary completion dates) + watch, Trials at Risk, digests, static page
  profile  merged company profile                            (= fdawatch profile)
  mcp      run the MCP server over stdio                     (= trialwatch-mcp)

options:
  --global on `trials search` / `papers search`: opt-in, off by default; adds labelled
           non-FDA/EMA registry link-outs and paper jurisdiction flags. Details: bcf --global --help

{DISCLAIMER}"""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--global":
        from biowatch.globalcov import HELP
        print(HELP); return 0
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE); return 0
    if argv[0] in ("-V", "--version"):
        print(__version__); return 0
    tool = ALIASES.get(argv[0], argv[0])
    if tool not in TOOLS:
        print(f"unknown tool {argv[0]!r}\n\n{USAGE}", file=sys.stderr); return 2
    rest = argv[1:]
    if argv[0] == "profile": rest = ["profile"] + rest
    mod = importlib.import_module(TOOLS[tool])
    if tool == "mcp": return mod.main()
    try:
        return mod.main(rest)
    except KeyboardInterrupt:
        return 130
    except Exception as e:  # friendly one-line errors; BCF_DEBUG=1 for the traceback
        if os.environ.get("BCF_DEBUG"): raise
        print(f"bcf {argv[0]}: error: {_explain(e)}", file=sys.stderr)
        return 1


def _explain(e: Exception) -> str:
    import requests
    if isinstance(e, requests.HTTPError) and e.response is not None:
        r = e.response
        host = r.url.split("/")[2] if "://" in r.url else r.url
        if r.status_code == 429:
            return f"{host} is rate-limiting requests (HTTP 429). Wait a minute and retry."
        if r.status_code >= 500:
            return f"{host} is having problems (HTTP {r.status_code}). Retry later."
        return f"{host} rejected the request (HTTP {r.status_code}). Check your arguments."
    if isinstance(e, (requests.ConnectionError, requests.Timeout)):
        return f"network problem reaching the data source ({type(e).__name__}). Check your connection and retry."
    return str(e) or type(e).__name__


if __name__ == "__main__":
    sys.exit(main())
