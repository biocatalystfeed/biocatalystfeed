"""dealwatch: licensing / collaboration deal terms from SEC EDGAR 8-K Item 1.01 filings (offline)."""
from dealwatch import core as c

CYTK = """<html><body><p>Item 1.01 Entry into a Material Definitive Agreement.</p>
<p>On December 8, 2026, Cytokinetics, Incorporated (the &#8220;Company&#8221;) entered into a Collaboration and License Agreement
(the &#8220;Collaboration Agreement&#8221;) with Medison Pharma Trading AG (&#8220;Medison&#8221;), pursuant to which the Company granted
Medison an exclusive license to develop and commercialize the Product in the Territory.</p>
<p>Under the Collaboration Agreement, Cytokinetics is entitled to receive a nonrefundable upfront payment of $100 million from Medison.</p>
<p>Cytokinetics is also eligible to receive up to $100 million in regulatory milestone payments upon approval of the Product and up to
$385 million in commercial milestone payments based on net sales.</p>
<p>In addition, Medison will pay Cytokinetics a royalty in the low thirties (30&#8217;s) percent range on net sales of the Product in the
Territory, subject to certain reductions.</p>
<p>This press release contains forward-looking statements, including statements about milestone payments of $485 million and royalty rates,
that involve risks and uncertainties.</p>
<p>Item 9.01 Financial Statements and Exhibits.</p></body></html>"""

SLXN = """Item 1.01 Entry into a Material Definitive Agreement. On December 7, 2026 (the &#8220; Effective Date &#8221;), Silexion
Therapeutics Corp, a Cayman Islands exempted company (the &#8220; Company &#8221; or &#8220; Silexion &#8221;), and NeuroSense Therapeutics Ltd.,
an Israeli company (Nasdaq: NRSN) (&#8220; NeuroSense &#8221;), entered into a strategic collaboration between the companies, reflected in a
License and Cooperation Agreement.
Upfront Consideration; Effectiveness of License As consideration for the license, Silexion Israel will pay NeuroSense US an up-front,
non-refundable license fee of $100,000 (the &#8220; License Fee &#8221;).
Royalties and Other Payments Silexion Israel will pay NeuroSense US: (i) a royalty of 25% of net sales of licensed products.
Item 9.01 Financial Statements and Exhibits."""

FINANCING = """Item 1.01 Entry into a Material Definitive Agreement. The Company entered into a securities purchase agreement with
certain investors for a registered direct offering. Item 9.01 Financial Statements and Exhibits."""


def test_item_101_extraction_stops_at_next_item():
    t = c.item_101_text(CYTK.replace("<p>", " ").replace("</p>", " "))
    assert "Collaboration and License Agreement" in t and "Financial Statements and Exhibits" not in t


def test_terms_partner_upfront_milestones_royalties():
    import html, re
    t = c.item_101_text(html.unescape(re.sub(r"<[^>]+>", " ", CYTK)))
    assert c.is_deal(t)
    assert c.extract_partner(t) == "Medison Pharma Trading AG"
    assert c.agreement_type(t) == "collaboration_and_license"
    terms = c.extract_terms(t)
    assert any("$100 million" in u["amounts"] for u in terms["upfront"])
    ms = " ".join(m["text"] for m in terms["milestones"])
    assert "$385 million" in ms and "forward-looking" not in ms
    roy = " ".join(r["text"] for r in terms["royalties"])
    assert "low thirties" in roy and "forward-looking" not in roy
    assert all("forward-looking" not in x["text"] for k in ("upfront", "milestones", "royalties") for x in terms[k])


def test_partner_named_before_entered_into_and_heading_skipped():
    import html
    t = c.item_101_text(html.unescape(SLXN))
    assert c.extract_partner(t) == "NeuroSense Therapeutics Ltd."
    terms = c.extract_terms(t)
    assert terms["upfront"] and all(u["amounts"] for u in terms["upfront"])
    assert any("25%" in r["rates"] for r in terms["royalties"])


def test_financing_is_not_a_deal():
    assert not c.is_deal(c.item_101_text(FINANCING))


class Fake:
    def __init__(self):
        self.docs = {}
        self.hits = []

    def add(self, adsh, text, sic="2836", items=("1.01", "9.01"), filed="2026-12-08", name="CYTOKINETICS INC (CYTK) (CIK 0001061983)"):
        self.hits.append({"_id": adsh + ":doc.htm", "_source": {"adsh": adsh, "sics": [sic], "items": list(items), "file_date": filed,
                                                              "display_names": [name], "ciks": ["1061983"], "form": "8-K"}})
        self.docs[adsh] = text

    def fts(self, q, ciks=None, forms=None, since=None, until=None, max_hits=None):
        return self.hits

    def ticker_cik(self, s):
        return "1061983" if s.upper() == "CYTK" else None

    def text(self, url):  # same tag stripping as SECClient.text
        import html, re
        t = re.sub(r"(?s)<[^>]+>", " ", self.docs[url.split("/")[-1]])
        return re.sub(r"\s+", " ", html.unescape(t).replace(" ", " "))


def _fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(c, "doc_url", lambda h: "https://www.sec.gov/Archives/" + h["_id"].split(":")[0])
    return f


def test_search_filters_sic_items_and_builds_records(monkeypatch):
    f = _fake(monkeypatch)
    f.add("0001-26-000001", CYTK)
    f.add("0001-26-000002", CYTK, sic="7372")          # not biotech/pharma
    f.add("0001-26-000003", CYTK, items=("8.01",))     # no Item 1.01
    f.add("0001-26-000004", FINANCING)
    rows = c.search(f, recent_days=30, today_="2026-12-16")
    assert [r["accession"] for r in rows] == ["0001-26-000001"]
    r = rows[0]
    assert r["ticker"] == "CYTK" and r["partner"] == "Medison Pharma Trading AG" and r["key"] == "deal:0001-26-000001"
    assert r["url"].startswith("https://www.sec.gov/Archives/") and "UNVERIFIED" in r["label"]
    assert "Medison Pharma Trading AG" in r["title"] and "upfront $100 million" in r["title"]
    assert c.search(f, partner="medison", recent_days=30, today_="2026-12-16")
    assert not c.search(f, partner="nobody", recent_days=30, today_="2026-12-16")
    assert c.search(f, with_terms_only=True, recent_days=30, today_="2026-12-16")


def test_watch_reports_new_deals(monkeypatch, tmp_path):
    f = _fake(monkeypatch)
    f.add("0001-26-000001", CYTK)
    st = c.store(str(tmp_path / "d.db"))
    a = c.run_watch(f, st, "w", recent_days=30, today_="2026-12-16")
    assert a["baseline"]
    f.add("0001-26-000005", SLXN, filed="2026-12-09", name="Silexion Therapeutics Corp (SLXN) (CIK 0002022416)")
    b = c.run_watch(f, st, "w", recent_days=30, today_="2026-12-16")
    assert not b["baseline"] and [x["kind"] for x in st.changes(watch="w")] == ["new_deal"]
    from biowatch.watches import list_watches
    assert any(w["tool"] == "deals" for w in list_watches(str(tmp_path / "d.db")))


def test_mcp_tools_registered():
    from trialwatch import mcp_server as m
    import asyncio
    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert {"licensing_deal_terms", "snapshot_licensing_deals", "licensing_deal_changes_since"} <= names


def test_search_bare_call_without_company_or_keyword(monkeypatch):
    f = _fake(monkeypatch)
    f.add("0001-26-000001", CYTK)
    rows = c.search(f, recent_days=30, today_="2026-12-16")
    assert [r["accession"] for r in rows] == ["0001-26-000001"]
    assert rows[0]["company"] == "CYTOKINETICS INC"


def test_search_retries_quoted_query_then_unquoted_fallback(monkeypatch):
    f = _fake(monkeypatch)
    f.add("0001-26-000001", CYTK)
    calls = []

    def flaky(q, ciks=None, forms=None, since=None, until=None, max_hits=None):
        calls.append(q)
        if q.startswith('"'):
            raise RuntimeError("sec.gov HTTP 500")
        return f.hits

    f.fts = flaky
    rows = c.search(f, recent_days=30, today_="2026-12-16")
    assert [r["accession"] for r in rows] == ["0001-26-000001"]
    assert any(q.startswith('"') for q in calls) and any(not q.startswith('"') and "license agreement" in q for q in calls)


def test_search_uses_combined_fallback_when_every_phrase_fails(monkeypatch):
    f = _fake(monkeypatch)
    f.add("0001-26-000001", CYTK)
    calls = []

    def flaky(q, ciks=None, forms=None, since=None, until=None, max_hits=None):
        calls.append(q)
        if " OR " in q:
            return f.hits
        raise RuntimeError("sec.gov HTTP 500")

    f.fts = flaky
    rows = c.search(f, recent_days=30, today_="2026-12-16")
    assert [r["accession"] for r in rows] == ["0001-26-000001"]
    assert any(" OR " in q for q in calls)


def test_search_raises_after_upstream_5xx_without_fallback_hits(monkeypatch):
    f = _fake(monkeypatch)

    def always_fail(q, ciks=None, forms=None, since=None, until=None, max_hits=None):
        raise RuntimeError("sec.gov HTTP 500")

    f.fts = always_fail
    try:
        c.search(f, recent_days=30, today_="2026-12-16")
        raise AssertionError("expected upstream failure")
    except RuntimeError as e:
        assert "500" in str(e)


def test_deal_client_retries_sec_5xx(monkeypatch):
    from biowatch import http
    from dealwatch.core import DealClient

    monkeypatch.setattr(http.time, "sleep", lambda s: None)

    class Resp:
        def __init__(self, code, payload=None):
            self.status_code, self.headers, self.url = code, {}, "https://efts.sec.gov/LATEST/search-index"
            self._payload = payload or {"hits": {"hits": [], "total": {"value": 0}}}
        def json(self): return self._payload
        def raise_for_status(self):
            if self.status_code >= 400:
                import requests
                raise requests.HTTPError(f"{self.status_code}", response=self)

    class Sess:
        def __init__(self):
            self.headers, self.n = {}, 0
        def request(self, *a, **k):
            self.n += 1
            if self.n == 1:
                return Resp(500)
            return Resp(200, {"hits": {"hits": [{"_id": "x"}], "total": {"value": 1}}})

    client = DealClient(min_interval=0, session=Sess())
    hits = client.fts('"license agreement"', forms="8-K", since="2026-11-21", until="2026-12-21")
    assert hits == [{"_id": "x"}] and client.s.n == 2

