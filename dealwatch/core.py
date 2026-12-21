"""Licensing and collaboration deal terms from SEC EDGAR 8-K filings (Item 1.01, Entry into a Material Definitive
Agreement), for biotech and pharma issuers. Free public data.

Source: U.S. Securities and Exchange Commission, EDGAR full-text search (https://efts.sec.gov/LATEST/search-index, the JSON
backend of https://www.sec.gov/edgar/search/) to find candidate 8-Ks, then the filing document on www.sec.gov/Archives.
Accessed under the SEC fair-access policy with the secwatch User-Agent (organisation + contact email, 0.2 s spacing;
SEC_USER_AGENT overrides). Public U.S. government data.

How a record is built:
  * Candidates: 8-K / 8-K/A filings whose text mentions a licence, collaboration, co-development, option or co-promotion
    agreement, filed in the window (default last 90 days). Only filings that list Item 1.01 and whose issuer has a
    biotech/pharma SIC code (2833, 2834, 2835, 2836, 8731) are read. At most `max_docs` filings are downloaded per call.
  * The Item 1.01 text is split into sentences. A filing counts as a deal when the Item 1.01 text mentions a licence,
    collaboration or similar agreement. Financings, credit agreements, mergers and employment agreements are skipped
    unless a licence/collaboration agreement is also described.
  * Terms are pulled with regular expressions from the sentences that state them: the counterparty (partner), agreement
    type, upfront payments (cash and equity), milestone payments (development, regulatory, commercial/sales), royalty
    terms, and profit/cost sharing. Every extracted term is a snippet of the filing text, labelled UNVERIFIED: regex
    extraction can miss terms, pick up the wrong number, or mix several agreements in one filing. Read the linked filing.

Informational only; not investment advice."""
from __future__ import annotations
import re
from datetime import date, timedelta
from secwatch.core import SECClient, doc_url
from biowatch.store import ItemStore

SOURCE = "U.S. SEC EDGAR 8-K filings, Item 1.01 (efts.sec.gov full-text search + www.sec.gov/Archives); public U.S. government data"
LABEL = ("UNVERIFIED - terms extracted by regex from 8-K Item 1.01 text; may be incomplete or misread, and one filing can "
         "cover several agreements. Read the linked filing. Not investment advice.")
SIC_BIOPHARMA = {"2833": "Medicinal chemicals & botanical products", "2834": "Pharmaceutical preparations",
                 "2835": "In vitro & in vivo diagnostic substances", "2836": "Biological products (no diagnostic substances)",
                 "8731": "Commercial physical & biological research"}
QUERIES = ('"license agreement"', '"licence agreement"', '"collaboration agreement"', '"collaboration and license"',
           '"license and collaboration"', '"co-development"', '"option agreement"')
DEAL_RE = re.compile(r"licen[cs]e|collaborat|co-?development|co-?promotion|option agreement|research and development agreement", re.I)
NON_DEAL_RE = re.compile(r"settlement|credit agreement|loan agreement|securities purchase agreement|underwriting agreement|merger agreement|"
                         r"employment agreement|sales agreement|at[- ]the[- ]market|indenture|note purchase", re.I)
ITEM_101 = re.compile(r"Item\s+1\.01\b", re.I)
NEXT_ITEM = re.compile(r"Item\s+(?:1\.0[2-5]|2\.0\d|3\.0\d|4\.0\d|5\.0\d|6\.0\d|7\.01|8\.01|9\.01)\b", re.I)
MONEY = r"(?:US\$|\$|USD\s*|EUR\s*|€|CHF\s*|£)\s?\d[\d,]*(?:\.\d+)?\s*(?:million|billion|thousand|M|B)?"
TRACKED = ("upfront", "milestones", "royalties", "partner")

AGREEMENT_TYPES = (("collaboration and licen", "collaboration_and_license"), ("licen", "license"), ("collaborat", "collaboration"),
                   ("co-development", "co_development"), ("co-promotion", "co_promotion"), ("option", "option"))
Q = r"[\"“”]"
PARTNER_PATTERNS = [
    re.compile(r"(?:agreement|agreements|letter)\b[^.]{0,200}?\bwith\s+(?P<p>[A-Z].{2,200}?)\s*\((?:collectively,?\s*|together,?\s*)?" + Q, re.I),
    re.compile(r"\band\s+(?P<p>[A-Z][^()]{2,120}?)(?:,\s+(?:a|an)\s+[^()]{2,80}?)?\s*(?:\([^()]{0,40}\)\s*)?\(" + Q + r"[^\"“”]{1,60}" + Q + r"\)\s*entered into", re.I),
    re.compile(r"(?:agreement|agreements)\b[^.]{0,200}?\bwith\s+(?P<p>[A-Z][A-Za-z0-9&.,'\- ]{2,120}?)(?:,|\.| and the Company|\s+pursuant)", re.I),
    re.compile(r"\bbetween\s+(?:the Company|the Registrant)\s+and\s+(?P<p>[A-Z][^(),.]{2,120})", re.I),
    re.compile(r",\s+and\s+(?P<p>[A-Z][^(),]{2,120}?)(?:,\s+(?:a|an)\s+[^()]{2,120}?)?\s*(?:\([^()]{0,60}\)\s*)*(?:" + Q + r"[^\"“”]{1,60}" + Q + r"\s*)?(?:\([^()]{0,60}\)\s*)*\)?,?\s*entered into", re.I),
]


def item_101_text(text: str) -> str:
    """Text of Item 1.01 (after the table of contents / cover), up to the next Item heading."""
    starts = [m.end() for m in ITEM_101.finditer(text)]
    best = ""
    for s in starts:
        nxt = NEXT_ITEM.search(text, s + 20)
        chunk = text[s: nxt.start() if nxt else s + 30000]
        if len(chunk) > len(best): best = chunk
    return best.strip()


def _sentences(t: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+(?=[A-Z(\"“])", t)
    merged = []
    for p in parts:  # re-join splits after abbreviations such as "U.S." / "Inc."
        if merged and re.search(r"\b(?:U\.S|Inc|Ltd|Corp|Co|No|Dr|Mr|Ms|Jr|St)\.$", merged[-1]): merged[-1] += " " + p
        else: merged.append(p)
    return [p.strip() for p in merged if p.strip()]


def _clean_partner(p: str) -> str | None:
    p = re.sub(r"\s+", " ", p or "").strip(" ,;:")
    p = re.sub(r"^(?:collectively,?\s*)", "", p)
    p = re.sub(r",\s+(?:a|an)\s+[^,]+$", "", p)
    p = re.split(r"\s+and\s+(?:subsequently|thereafter|later)\b", p)[0]
    if not p or len(p) > 160 or re.match(r"(?i)(the|respect|its|their|each|such)\b", p): return None
    if re.search(r"(?i)securities and exchange commission|\bagreement\b", p): return None
    return p


def extract_partner(t: str) -> str | None:
    for rx in PARTNER_PATTERNS:
        m = rx.search(t)
        if m:
            p = _clean_partner(m.group("p"))
            if p: return p
    return None


def _amounts(s: str) -> list[str]:
    return [re.sub(r"\s+", " ", a).strip() for a in re.findall(MONEY, s)]


def _snip(s: str, n: int = 500) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " ..."


def extract_terms(t: str) -> dict:
    upfront, equity, milestones, royalties, sharing = [], [], [], [], []
    for s in _sentences(t):
        low = s.lower()
        if "forward-looking" in low or "risks and uncertainties" in low or "private securities litigation reform" in low:
            continue
        if "milestone" in low and not _amounts(s) and re.search(r"terminat|development milestones or", low):
            continue
        if "milestone" in low and re.search(r"net proceeds|monetization", low):
            continue
        if not _amounts(s) and len(s) < 40:
            continue  # heading such as "Upfront Consideration;"
        if "upfront" in low or "up-front" in low or "up front" in low:
            (equity if re.search(r"shares|common stock|equity", s, re.I) and not re.search(r"cash", s, re.I) else upfront).append(
                {"amounts": _amounts(s), "text": _snip(s)})
        if "milestone" in low:
            kind = ("development" if "development" in low else "regulatory" if "regulatory" in low or "approval" in low
                    else "commercial" if re.search(r"commercial|sales", low) else "other")
            milestones.append({"kind": kind, "amounts": _amounts(s), "text": _snip(s)})
        if "royalt" in low:
            if not re.search(r"\d|single|double|teen|thirt|twent|percent|%", low):
                continue  # e.g. "royalty-bearing license" or "royalty term" without a rate
            rates = re.findall(r"(?:(?:low|mid|high)[- ](?:single|double)[- ]digit(?:\s+percentage)?(?:\s+to\s+(?:low|mid|high)[- ](?:single|double)[- ]digit|\s+to\s+a\s+mid-teen\w*)?|(?:low|mid|high)[- ]\w+\s*\(\d+['’]?s\)\s*percent(?:\s+range)?|\d{1,2}(?:\.\d+)?\s*(?:%|percent)|(?:single|double)[- ]digit\s+royalt\w*)", s, re.I)
            rates = [re.sub(r"\s+", " ", x) for x in rates]
            duration = re.search(r"royalt\w* (?:are|is|shall be) payable|royalty term", low)
            if not rates and (duration or not re.search(r"tiered|rate", low)):
                continue  # grant or duration sentence with no stated rate
            royalties.append({"rates": rates, "text": _snip(s)})
        if re.search(r"profit[- ]shar|cost[- ]shar|share (?:profits|costs)|split (?:profits|costs)", low):
            sharing.append({"text": _snip(s)})
    return {"upfront": upfront[:4], "equity_upfront": equity[:3], "milestones": milestones[:8], "royalties": royalties[:4],
            "profit_or_cost_sharing": sharing[:3]}


def agreement_type(t: str) -> str | None:
    head = t[:1500].lower()
    for frag, name in AGREEMENT_TYPES:
        if frag in head: return name
    for frag, name in AGREEMENT_TYPES:
        if frag in t.lower(): return name
    return None


def is_deal(t: str) -> bool:
    if not DEAL_RE.search(t): return False
    if re.search(r"settlement", t[:600], re.I): return False
    if NON_DEAL_RE.search(t[:1200]) and not re.search(r"licen[cs]e agreement|collaboration agreement|collaboration and licen", t, re.I):
        return False
    return True


class DealClient(SECClient):
    pass


def _ticker(display: str) -> str | None:
    m = re.search(r"\(([A-Z.\-]{1,6})(?:,\s*[A-Z.\-]{1,6})*\)\s*\(CIK", display or "")
    return m.group(1) if m else None


def _fts(client: DealClient, q: str, ciks: list[str] | None, since: str, until: str, max_hits: int) -> list[dict]:
    """EDGAR full-text search with an unquoted fallback when the quoted phrase query fails upstream."""
    try:
        return list(client.fts(q, ciks=ciks, forms="8-K", since=since, until=until, max_hits=max_hits))
    except Exception:
        bare = q.replace('"', "")
        if bare != q:
            return list(client.fts(bare, ciks=ciks, forms="8-K", since=since, until=until, max_hits=max_hits))
        raise


def candidates(client: DealClient, since: str, until: str, company: str | None = None, max_hits: int = 300) -> list[dict]:
    seen, out = set(), []
    ciks = None
    if company:
        s = company.strip()
        if re.fullmatch(r"(?i)(cik)?\s*\d{1,10}", s): ciks = [re.sub(r"\D", "", s)]
        else:
            cik = client.ticker_cik(s)
            if cik: ciks = [cik]
    searched, last = 0, None

    def ingest(hits: list[dict]) -> None:
        for h in hits:
            src = h.get("_source", {})
            adsh = src.get("adsh") or h.get("_id", "").split(":")[0]
            if adsh in seen: continue
            seen.add(adsh)
            if "1.01" not in (src.get("items") or []): continue
            sic = (src.get("sics") or [""])[0]
            if sic not in SIC_BIOPHARMA: continue
            out.append({"hit": h, "src": src, "adsh": adsh, "sic": sic})

    # Bare searches (no company/keyword) run every deal phrase. Keep going if one phrase fails after retry/fallback.
    for q in QUERIES:
        try:
            ingest(_fts(client, q, ciks, since, until, max_hits)); searched += 1
        except Exception as e:
            last = e
    if not searched:
        try:
            ingest(_fts(client, " OR ".join(QUERIES), ciks, since, until, max_hits)); searched += 1
        except Exception as e:
            last = e
    if not searched and last:
        raise last
    if company and not ciks:
        c = company.lower()
        out = [o for o in out if c in " ".join(o["src"].get("display_names") or []).lower()]
    return sorted(out, key=lambda o: o["src"].get("file_date") or "", reverse=True)


def record(client: DealClient, c: dict) -> dict | None:
    src, h = c["src"], c["hit"]
    url = doc_url(h)
    try: text = client.text(url)
    except Exception: return None
    t = item_101_text(text)
    if not t or not is_deal(t): return None
    dn = (src.get("display_names") or [""])[0]
    company = dn.replace("  (", " (").split(" (")[0].strip()
    terms = extract_terms(t)
    partner = extract_partner(t)
    filed = src.get("file_date")
    rec = {"key": f"deal:{c['adsh']}", "accession": c["adsh"], "company": company, "ticker": _ticker(dn),
           "cik": str(src.get("ciks", [""])[0]).zfill(10), "sic": c["sic"], "sic_description": SIC_BIOPHARMA.get(c["sic"]),
           "form": src.get("form"), "filed": filed, "items": src.get("items") or [],
           "partner": partner, "agreement_type": agreement_type(t), **terms,
           "item_101_excerpt": _snip(t, 700), "label": LABEL, "url": url, "source": SOURCE}
    rec["date"] = filed
    terms_short = []
    ups = [a for u in terms["upfront"] for a in u["amounts"]][:1]
    if ups: terms_short.append("upfront " + ups[0])
    rec["title"] = f"{company}" + (f" ({rec['ticker']})" if rec["ticker"] else "") + f" 8-K {filed}: " + \
        (rec["agreement_type"] or "deal").replace("_", " ") + (f" with {partner}" if partner else "") + \
        (f"; {terms_short[0]}" if terms_short else "")
    return rec


def _has(rec: dict, kw: str) -> bool:
    hay = " ".join([rec.get("company") or "", rec.get("partner") or "", rec.get("item_101_excerpt") or "",
                    " ".join(x["text"] for k in ("upfront", "milestones", "royalties") for x in rec.get(k) or [])]).lower()
    return kw.lower() in hay


def search(client: DealClient, company: str | None = None, partner: str | None = None, keyword: str | None = None,
           since: str | None = None, until: str | None = None, recent_days: int | None = None,
           with_terms_only: bool = False, max_docs: int = 40, max_records: int = 50, today_: str | None = None) -> list[dict]:
    """Licensing / collaboration deals disclosed in biotech and pharma 8-Ks (Item 1.01), newest filing first."""
    today = today_ or date.today().isoformat()
    until = until or today
    if recent_days is None and not since: recent_days = 90
    if recent_days is not None:
        lo = (date.fromisoformat(today) - timedelta(days=int(recent_days))).isoformat()
        since = max(since, lo) if since else lo
    out, read = [], 0
    for c in candidates(client, since, until, company=company):
        if read >= max_docs or len(out) >= max_records: break
        read += 1
        r = record(client, c)
        if not r: continue
        if partner and partner.lower() not in ((r["partner"] or "") + " " + r["item_101_excerpt"]).lower(): continue
        if keyword and not _has(r, keyword): continue
        if with_terms_only and not (r["upfront"] or r["milestones"] or r["royalties"]): continue
        out.append(r)
    return out


def store(path: str) -> ItemStore:
    return ItemStore(path, "deal", TRACKED, new_kind="new_deal")


def run_watch(client: DealClient, st: ItemStore, watch: str, **kw) -> dict:
    """Snapshot matching deals; new filings since the previous run are reported as new_deal."""
    kw.setdefault("max_records", 200)
    rows = search(client, **kw)
    info = st.ingest(watch, rows, query={k: v for k, v in kw.items() if k != "today_"})
    info["changes_detail"] = st.changes(watch=watch, run_id=info["run_id"])
    return info
