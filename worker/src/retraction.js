const __name = (target, value) => target;
var RETRACTION_VERSION = "0.1.1";
var MAILTO = "contact@biocat.ai";
var UA = "BioCatalystFeed-retraction/0.1 (+https://biocat.ai; mailto:contact@biocat.ai)";
var OA_MAX = 40;
var EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils";
var ATTRIBUTION = "Sources: PubMed/MEDLINE (U.S. National Library of Medicine, NCBI E-utilities); Crossref metadata (CC0), including retraction records from the Retraction Watch Database (The Center for Scientific Integrity, made openly available via Crossref); OpenAlex (CC0).";
var NOTE = "Retraction status from public records (PubMed, Crossref incl. Retraction Watch, OpenAlex). 'none_found' means no notice was found in these sources, not that the paper is sound. Informational only; not medical or investment advice.";
var RETRACT = /* @__PURE__ */ new Set(["retraction", "retracted", "withdrawal", "withdrawn", "removal", "removed"]);
var PARTIAL = /* @__PURE__ */ new Set(["partial_retraction", "partial-retraction"]);
var EOC = /* @__PURE__ */ new Set(["expression_of_concern", "expression-of-concern", "concern"]);
var CORR = /* @__PURE__ */ new Set(["correction", "erratum", "corrigendum", "correction_and_republication", "corrected_and_republished", "addendum", "clarification"]);
var PM_MAP = { RetractionIn: "retraction", PartialRetractionIn: "partial_retraction", ExpressionOfConcernIn: "expression_of_concern", ErratumIn: "erratum", CorrectedandRepublishedIn: "corrected_and_republished" };
var NOTICE_PT = /* @__PURE__ */ new Set(["Retraction of Publication", "Retraction Notice", "Expression of Concern", "Published Erratum", "Erratum"]);
function kindOf(t) {
  t = String(t || "").toLowerCase().replace(/ /g, "_");
  if (PARTIAL.has(t)) return "partial_retraction";
  if (RETRACT.has(t)) return "retraction";
  if (EOC.has(t)) return "expression_of_concern";
  if (CORR.has(t)) return "correction";
  return null;
}
__name(kindOf, "kindOf");
function classify(pm, cr, oa) {
  const events = [], pts = new Set(pm?.pub_types || []);
  for (const [rt, p, src] of pm?.cc || []) {
    const k = PM_MAP[rt];
    if (k) events.push({ kind: kindOf(k) || "correction", type: k, source: "PubMed", date: null, notice: src || null, link: p ? `https://pubmed.ncbi.nlm.nih.gov/${p}/` : null });
  }
  if (pts.has("Retracted Publication") && !events.some((e) => e.kind === "retraction" && e.source === "PubMed"))
    events.push({ kind: "retraction", type: "Retracted Publication (pub type)", source: "PubMed", date: null, notice: null, link: null });
  for (const u of cr?.updated_by || []) {
    const k = kindOf(u.type);
    if (k) events.push({ kind: k, type: u.type, source: u.source === "retraction-watch" ? "Crossref (Retraction Watch)" : "Crossref", date: u.date || null, notice: u.doi || null, link: u.doi ? `https://doi.org/${u.doi}` : null });
  }
  if (oa?.is_retracted) events.push({ kind: "retraction", type: "is_retracted", source: "OpenAlex", date: null, notice: null, link: oa.id || null });
  const by = {};
  for (const e of events) (by[e.kind] ||= /* @__PURE__ */ new Set()).add(e.source.split(" ")[0]);
  const crNotice = (cr?.update_to || []).filter((u) => kindOf(u.type));
  const isNotice = [...pts].some((p) => NOTICE_PT.has(p)) || !pm && crNotice.length > 0 && !(cr?.updated_by || []).length;
  const r = by.retraction || /* @__PURE__ */ new Set();
  let status;
  if (isNotice) status = "is_notice";
  else if (r.has("PubMed") || r.has("Crossref")) status = "retracted";
  else if (by.partial_retraction) status = "partially_retracted";
  else if (by.expression_of_concern) status = "expression_of_concern";
  else if (r.size) status = "possible_retraction";
  else if (by.correction) status = "corrected";
  else status = "none_found";
  const checked = [["PubMed", pm], ["Crossref", cr && cr.found], ["OpenAlex", oa && oa.found !== false]].filter(([, v]) => v).map(([s]) => s);
  const main = { retracted: "retraction", partially_retracted: "partial_retraction", expression_of_concern: "expression_of_concern", possible_retraction: "retraction", corrected: "correction" }[status];
  const agree = main ? [...by[main] || []].sort() : [];
  const dates = events.filter((e) => e.kind === main && e.date).map((e) => e.date).sort();
  return {
    status,
    warning: ["retracted", "partially_retracted", "expression_of_concern"].includes(status),
    agreement: { sources_reporting: agree, sources_checked: checked, n: agree.length, of: checked.length },
    first_notice_date: dates[0] || null,
    events
  };
}
__name(classify, "classify");
var ML_MAP = { RIN: "RetractionIn", PRIN: "PartialRetractionIn", ECI: "ExpressionOfConcernIn", EIN: "ErratumIn", CRI: "CorrectedandRepublishedIn" };
function parseMedline(txt) {
  const out = {};
  let rec = null;
  for (const m of txt.matchAll(/^(PMID|TI  |PT  |AID |RIN |PRIN|ECI |EIN |CRI )- (.*(?:\r?\n {6}.*)*)/gm)) {
    const tag = m[1].trim(), v = m[2].replace(/\s+/g, " ").trim();
    if (tag === "PMID") {
      rec = { pmid: v, doi: null, title: "", pub_types: [], cc: [] };
      out[v] = rec;
    } else if (!rec) continue;
    else if (tag === "TI") rec.title = v;
    else if (tag === "PT") rec.pub_types.push(v);
    else if (tag === "AID") {
      if (v.endsWith("[doi]") && !rec.doi) rec.doi = v.slice(0, -5).trim().toLowerCase();
    } else rec.cc.push([ML_MAP[tag], (/PMID: (\d+)/.exec(v) || [])[1] || null, v.replace(/\s*PMID: \d+$/, "") || null]);
  }
  return out;
}
__name(parseMedline, "parseMedline");
async function get(url, as = "json", retry = /eutils\.ncbi/.test(url) ? 2 : 0) {
  try {
    const r = await fetch(url, { headers: { "user-agent": UA, accept: as === "json" ? "application/json" : "application/xml" }, signal: AbortSignal.timeout(15e3) });
    if (r.status === 429 && retry > 0) {
      await new Promise((ok) => setTimeout(ok, 1100));
      return get(url, as, retry - 1);
    }
    if (!r.ok) return { err: `${new URL(url).host} HTTP ${r.status}` };
    return { v: as === "json" ? await r.json() : await r.text() };
  } catch (e) {
    return { err: `${new URL(url).host} ${e.name === "TimeoutError" ? "timeout" : "unavailable"}` };
  }
}
__name(get, "get");
function normIds(ids) {
  const out = [], bad = [];
  for (let s of (Array.isArray(ids) ? ids : [ids]).slice(0, 50)) {
    s = String(s || "").trim().replace(/^https?:\/\/(dx\.)?doi\.org\//i, "").replace(/^doi:\s*/i, "").replace(/^pmid:\s*/i, "");
    if (/^\d{1,9}$/.test(s)) out.push({ id: s, pmid: s });
    else if (/^10\.\d{4,9}\/\S+$/.test(s)) out.push({ id: s, doi: s.toLowerCase() });
    else if (s) bad.push(s);
  }
  return { out, bad };
}
__name(normIds, "normIds");
async function checkMany(ids, { openalex = true } = {}) {
  const { out: items, bad } = normIds(ids), errors = [];
  const doiItems = items.filter((i) => i.doi);
  if (doiItems.length) {
    const q = new URLSearchParams({ db: "pubmed", tool: "biocatalystfeed", email: MAILTO, retmode: "json", retmax: "200", term: doiItems.map((i) => `"${i.doi.replace(/"/g, "")}"[doi]`).join(" OR ") });
    const r = await get(`${EUTILS}/esearch.fcgi?${q}`);
    if (r.err) errors.push(r.err);
    var extra = r.v?.esearchresult?.idlist || [];
  }
  const pmids = [.../* @__PURE__ */ new Set([...items.filter((i) => i.pmid).map((i) => i.pmid), ...extra || []])];
  let pm = {}, pmOk = !pmids.length;
  if (pmids.length) {
    const r = await get(`${EUTILS}/efetch.fcgi?db=pubmed&tool=biocatalystfeed&email=${MAILTO}&rettype=medline&retmode=text&id=${pmids.join(",")}`, "text");
    if (r.err) errors.push(r.err);
    else {
      pm = parseMedline(r.v);
      pmOk = true;
    }
  }
  const byDoi = {};
  for (const rec of Object.values(pm)) if (rec.doi) byDoi[rec.doi] = rec;
  for (const i of items) {
    const rec = i.pmid ? pm[i.pmid] : byDoi[i.doi];
    i.rec = rec || null;
    i.doi = i.doi || rec?.doi || null;
    i.pmid = i.pmid || rec?.pmid || null;
  }
  const dois = [...new Set(items.map((i) => i.doi).filter(Boolean))];
  const cr = {}, oa = {};
  let crOk = false, oaOk = false;
  await Promise.all([
    (async () => {
      if (!dois.length) return;
      const r = await get(`https://api.crossref.org/works?filter=${dois.map((d) => "doi:" + encodeURIComponent(d)).join(",")}&rows=100&select=DOI,type,updated-by,update-to&mailto=${MAILTO}`);
      if (r.err) {
        errors.push(r.err);
        return;
      }
      crOk = true;
      for (const m of r.v?.message?.items || []) cr[String(m.DOI).toLowerCase()] = {
        found: true,
        type: m.type,
        updated_by: (m["updated-by"] || []).map((u) => ({ type: String(u.type || "").toLowerCase(), doi: u.DOI, source: u.source, date: (u.updated?.["date-time"] || "").slice(0, 10) })),
        update_to: (m["update-to"] || []).map((u) => ({ type: String(u.type || "").toLowerCase(), doi: u.DOI }))
      };
    })(),
    (async () => {
      if (!openalex || !dois.length) return;
      const todo = dois.slice(0, OA_MAX);
      let fails = 0;
      for (let i = 0; i < todo.length; i += 5) await Promise.all(todo.slice(i, i + 5).map(async (d) => {
        const r = await get(`https://api.openalex.org/works/doi:${encodeURIComponent(d).replace(/%2F/g, "/")}?select=id,doi,is_retracted&mailto=${MAILTO}`, "json", 1);
        if (r.err) {
          if (!/HTTP 404/.test(r.err)) fails++;
          else oa[d] = { found: false };
          return;
        }
        oa[d] = { found: true, id: r.v.id, is_retracted: !!r.v.is_retracted };
      }));
      if (fails) errors.push(`api.openalex.org: ${fails} lookup(s) failed`);
      if (dois.length > OA_MAX) errors.push(`api.openalex.org: only the first ${OA_MAX} DOIs checked (others: PubMed + Crossref only)`);
      oaOk = fails === 0 && dois.length <= OA_MAX;
    })()
  ]);
  const results = items.map((i) => {
    const c = i.doi ? cr[i.doi] || (crOk ? { found: false } : null) : null;
    const o = i.doi ? oa[i.doi] || (oaOk ? { found: false } : null) : null;
    return {
      id: i.id,
      pmid: i.pmid,
      doi: i.doi,
      title: i.rec?.title || null,
      ...classify(i.rec, c, o),
      pubmed_url: i.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${i.pmid}/` : null,
      doi_url: i.doi ? `https://doi.org/${i.doi}` : null
    };
  });
  return {
    results,
    invalid_ids: bad,
    errors,
    sources_ok: { pubmed: pmOk, crossref: crOk || !dois.length, openalex: !openalex || oaOk || !dois.length },
    note: NOTE,
    attribution: ATTRIBUTION,
    version: RETRACTION_VERSION,
    checked_at: (/* @__PURE__ */ new Date()).toISOString().replace(/\.\d+Z$/, "Z")
  };
}
__name(checkMany, "checkMany");
async function checkCached(ids, opts = {}) {
  const { out } = normIds(ids);
  const key = new Request(`https://bcf-cache.internal/retraction/${RETRACTION_VERSION}/${opts.openalex === false ? "no-oa/" : ""}${encodeURIComponent(out.map((i) => i.id.toLowerCase()).sort().join(","))}`);
  const cache = typeof caches !== "undefined" ? caches.default : null;
  if (cache) {
    const hit2 = await cache.match(key);
    if (hit2) return { ...await hit2.json(), cached: true };
  }
  const res = await checkMany(ids, opts);
  const ttl = !res.errors.length ? 86400 : res.sources_ok.pubmed && res.sources_ok.crossref ? 3600 : 0;
  if (cache && ttl) await cache.put(key, new Response(JSON.stringify(res), { headers: { "content-type": "application/json", "cache-control": `public, max-age=${ttl}` } }));
  return { ...res, cached: false };
}
__name(checkCached, "checkCached");
var RETRACTION_TOOL = {
  noEnrich: true,
  description: "Verify whether papers have a retraction, partial retraction, expression of concern, or correction notice. Checks up to 50 PMIDs or DOIs. none_found means no notice was found, not that the paper is sound. Every result includes notice links. Read-only. Not medical or investment advice. " + ATTRIBUTION,
  inputSchema: { type: "object", required: ["ids"], properties: {
    ids: { type: "array", items: { type: "string" }, maxItems: 50, description: "PMIDs (e.g. '9500320') or DOIs (e.g. '10.1056/NEJMoa2021436'); up to 50." },
    openalex: { type: "boolean", default: true, description: "Also check OpenAlex is_retracted (only ever yields 'possible_retraction' on its own)." }
  } },
  async run(a) {
    const ids = Array.isArray(a.ids) ? a.ids : a.ids != null ? [a.ids] : [];
    if (!ids.length) throw new Error("ids: give 1-50 PMIDs or DOIs");
    if (ids.length > 50) throw new Error("ids: at most 50 per call");
    return checkCached(ids, { openalex: a.openalex !== false });
  }
};


export { RETRACTION_TOOL };
