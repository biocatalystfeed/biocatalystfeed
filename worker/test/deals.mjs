// Offline unit tests for hosted licensing_deal_terms: bare calls and SEC 5xx retry/fallback.
import { makeWave1Tools } from "../src/wave1.js";

globalThis.__BCF_TEST__ = true;

const CYTK = `Item 1.01 Entry into a Material Definitive Agreement.
On December 8, 2026, Cytokinetics, Incorporated (the "Company") entered into a Collaboration and License Agreement
(the "Collaboration Agreement") with Medison Pharma Trading AG ("Medison"), pursuant to which the Company granted
Medison an exclusive license to develop and commercialize the Product in the Territory.
Under the Collaboration Agreement, Cytokinetics is entitled to receive a nonrefundable upfront payment of $100 million from Medison.
Cytokinetics is also eligible to receive up to $100 million in regulatory milestone payments upon approval of the Product and up to
$385 million in commercial milestone payments based on net sales.
In addition, Medison will pay Cytokinetics a royalty in the low thirties percent range on net sales of the Product in the Territory.
Item 9.01 Financial Statements and Exhibits.`;

const hit = {
  _id: "0001-26-000001:cytk-8k.htm",
  _source: {
    adsh: "0001-26-000001", sics: ["2836"], items: ["1.01", "9.01"], file_date: "2026-12-08",
    display_names: ["CYTOKINETICS INC (CYTK) (CIK 0001061983)"], ciks: ["1061983"], form: "8-K",
  },
};
const eftsOk = { hits: { hits: [hit], total: { value: 1 } } };

function jsonRes(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => (typeof body === "string" ? body : JSON.stringify(body)),
  };
}

function installFetch(handler) {
  const calls = [];
  globalThis.fetch = async (url) => {
    const u = String(url);
    calls.push(u);
    return handler(u, calls);
  };
  return calls;
}

const tools = makeWave1Tools({ getJSON: async () => ({}), ctSponsor: (s) => s });
const run = (args) => tools.licensing_deal_terms.run(args);

function assert(cond, msg) { if (!cond) throw new Error(msg); }

// Bare {days:30}: no company/keyword, still queries EDGAR and returns the deal.
{
  const calls = installFetch((u) => {
    if (u.includes("efts.sec.gov")) return jsonRes(200, eftsOk);
    if (u.includes("/Archives/")) return jsonRes(200, CYTK);
    throw new Error("unexpected " + u);
  });
  const rows = await run({ days: 30 });
  assert(rows.length === 1 && rows[0].accession === "0001-26-000001", "bare call should return the deal");
  assert(rows[0].partner === "Medison Pharma Trading AG", "partner extract");
  const efts = calls.filter(u => u.includes("efts.sec.gov"));
  assert(efts.length >= 1, "bare call must query EFTS");
  assert(efts.every(u => !/[?&]ciks=/.test(u)), "bare call must not send a CIK filter");
  assert(efts.some(u => /startdt=/.test(u) && /enddt=/.test(u)), "bare call must send the date window");
  console.log("bare days=30 ok", rows[0].company, rows[0].filed);
}

// Transient SEC 500 on the first EFTS attempt is retried and then succeeds.
{
  let n = 0;
  installFetch((u) => {
    if (u.includes("efts.sec.gov")) {
      n++;
      if (n === 1) return jsonRes(500, "upstream error");
      return jsonRes(200, eftsOk);
    }
    if (u.includes("/Archives/")) return jsonRes(200, CYTK);
    throw new Error("unexpected " + u);
  });
  const rows = await run({ days: 30 });
  assert(rows.length === 1, "retry after 500 should still return the deal");
  assert(n >= 2, "expected a retry after HTTP 500");
  console.log("retry 500 ok", n);
}

// Quoted phrase 500s, unquoted fallback succeeds.
{
  installFetch((u) => {
    if (u.includes("efts.sec.gov")) {
      const q = new URL(u).searchParams.get("q") || "";
      if (q.includes('"')) return jsonRes(500, "quoted query failed");
      return jsonRes(200, eftsOk);
    }
    if (u.includes("/Archives/")) return jsonRes(200, CYTK);
    throw new Error("unexpected " + u);
  });
  const rows = await run({ days: 30 });
  assert(rows.length === 1, "unquoted fallback should return the deal");
  console.log("unquoted fallback ok");
}

// Every phrase fails, combined OR fallback succeeds.
{
  installFetch((u) => {
    if (u.includes("efts.sec.gov")) {
      const q = new URL(u).searchParams.get("q") || "";
      if (q.includes(" OR ")) return jsonRes(200, eftsOk);
      return jsonRes(500, "phrase failed");
    }
    if (u.includes("/Archives/")) return jsonRes(200, CYTK);
    throw new Error("unexpected " + u);
  });
  const rows = await run({ days: 30 });
  assert(rows.length === 1, "combined fallback should return the deal");
  console.log("combined fallback ok");
}

// Persistent 5xx becomes a handled error, not a raw uncaught failure.
{
  installFetch((u) => {
    if (u.includes("efts.sec.gov") || u.includes("company_tickers")) return jsonRes(500, "down");
    throw new Error("unexpected " + u);
  });
  let err = null;
  try { await run({ days: 30 }); } catch (e) { err = e; }
  assert(err && /temporarily unavailable/.test(err.message), "persistent 5xx should be handled: " + (err && err.message));
  assert(!/HTTP 500/.test(err.message), "should not surface raw sec.gov HTTP 500");
  console.log("handled 5xx ok");
}

console.log("deals unit ok");
