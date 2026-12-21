// Wave 1 hosted read-only tools: company view, FDA exclusivity books, EU/Canada approvals, licensing deals.
// Bulk sources use the same snapshot-then-live pattern as rems_programs / health_canada_submissions.
const UA = "BioCatalystFeed-hosted (+https://github.com/biocatalystfeed/biocatalystfeed; contact@biocat.ai)";
const SEC_UA = "BioCatalystFeed contact@biocat.ai";
const snapBase = () => (globalThis.__BCF_SNAP || "https://biocat.ai/data/hosted/").replace(/\/?$/, "/");
const DAY = 864e5;
const PROV = "Every record includes source_url, verified_as_of, and verify_hash. Read-only. Not medical or investment advice.";
const clamp = (n, hi, d, lo = 1) => Math.max(lo, Math.min(Number.isFinite(+n) ? Math.floor(+n) : d, hi));
const L = x => x == null || x === "" ? [] : Array.isArray(x) ? x.filter(v => v != null && v !== "").map(String) : [String(x)];
const low = s => String(s ?? "").toLowerCase();
const todayUTC = () => new Date().toISOString().slice(0, 10);
const isoDay = (n = 0) => new Date(Date.now() + n * DAY).toISOString().slice(0, 10);
const anyIn = (hay, terms) => { const h = low(Array.isArray(hay) ? hay.join(" ") : hay); return terms.some(t => h.includes(low(t))); };
const dropExcluded = (rows, ex, fields) => { const e = L(ex); return e.length ? rows.filter(r => !anyIn(fields.map(f => r[f] ?? "").join(" "), e)) : rows; };
const ymd8 = d => /^\d{8}$/.test(d || "") ? `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6)}` : (d || null);
const SA = d => ({ type: "array", items: { type: "string" }, description: d });

async function fetchOk(url, what, timeout = 20000, headers = {}) {
  let r;
  for (let attempt = 0; attempt < 2; attempt++) {
    try { r = await fetch(url, { headers: { "user-agent": UA, ...headers }, signal: AbortSignal.timeout(timeout) }); }
    catch (e) { throw new Error(`${what} unavailable (${e.name === "TimeoutError" ? "timed out" : "network error"}); try again later`); }
    if (r.ok) return r;
    if (![429, 500, 502, 503, 504].includes(r.status) || attempt) break;
    await new Promise(s => setTimeout(s, 1500));
  }
  throw new Error(`${what} HTTP ${r.status}`);
}
async function cached(key, ttlSec, compute) {
  const cache = globalThis.caches?.default;
  const req = new Request("https://bcf-hosted-cache.invalid/" + key);
  if (cache) { const hit = await cache.match(req); if (hit) return hit.json(); }
  const val = await compute();
  if (cache) await cache.put(req, new Response(JSON.stringify(val), { headers: { "content-type": "application/json", "cache-control": "public, max-age=" + ttlSec } }));
  return val;
}
const memo = new Map();
async function memoized(key, ttlMs, load) {
  const m = memo.get(key);
  if (m && Date.now() - m.t < ttlMs) return m.v;
  const v = await load();
  memo.set(key, { t: Date.now(), v });
  return v;
}
async function snapshot(name) {
  const r = await fetch(snapBase() + name, { headers: { "user-agent": UA }, cf: { cacheTtl: 3600, cacheEverything: true }, signal: AbortSignal.timeout(20000) });
  if (!r.ok) throw new Error("snapshot " + name + " HTTP " + r.status);
  const d = await r.json();
  if (!Array.isArray(d.records) || !d.records.length) throw new Error("snapshot " + name + " is empty");
  return { records: d.records, as_of: d.generated_at || null, from: "snapshot" };
}

// ---- Orange Book via openFDA JSON (Worker-friendly; the monthly ZIP is blocked or bulky on some networks).
const OB_SOURCE = "U.S. Food and Drug Administration, Orange Book via openFDA (open.fda.gov); public domain";
const OB_PAGE = (t, n) => `https://www.accessdata.fda.gov/scripts/cder/ob/results_product.cfm?Appl_Type=${t}&Appl_No=${n}`;
function obApp(a) {
  const m = /^(?:(NDA|ANDA|N|A)\s*)?(\d{1,6})$/i.exec(String(a || "").trim());
  if (!m) throw new Error("application must look like 'NDA 209637', 'ANDA 215328' or '209637'");
  const t = (m[1] || "").toUpperCase();
  return [{ NDA: "N", N: "N", ANDA: "A", A: "A" }[t] || null, m[2].padStart(6, "0")];
}
function obListings(rows) {
  const merged = new Map();
  for (const row of rows) {
    const p = (row.products || [])[0] || {};
    const t = p.application_type, n = p.application_number;
    if (!t || !n) continue;
    const trade = [...new Set((row.products || []).map(x => x.brand_name).filter(Boolean))].join("; ") || null;
    const ingredient = [...new Set((row.products || []).flatMap(x => (x.active_ingredients || []).map(i => i.name)).filter(Boolean))].join("; ") || null;
    const applicant = p.application_full_name || p.application_name || null;
    const add = (kind, code, exp, extra) => {
      if (!code) return;
      const key = `ob:${t}${n}:${kind}:${code}`;
      let m = merged.get(key);
      if (!m) {
        m = { key, kind, code, application: `${t === "N" ? "NDA" : t === "A" ? "ANDA" : t} ${n}`, appl_type: t, appl_no: n,
          trade_name: trade, ingredient, applicant, products: [], expires: exp, pediatric: kind === "patent" && String(code).endsWith("*PED") || kind === "exclusivity" && String(code).startsWith("PED"),
          url: OB_PAGE(t, n), source: OB_SOURCE, source_url: `https://api.fda.gov/drug/orangebook.json?search=products.application_number:${n}`, ...extra };
        merged.set(key, m);
      }
      if (row.product_number && !m.products.includes(row.product_number)) m.products.push(row.product_number);
      if (exp && (!m.expires || exp > m.expires)) m.expires = exp;
    };
    for (const pat of row.patents || []) add("patent", pat.patent_number, ymd8(pat.expiration_date), {
      drug_substance: !!pat.drug_substance_flag, drug_product: !!pat.drug_product_flag, delisted: !!pat.patent_delist_flag,
      use_codes: pat.patent_use_code ? [pat.patent_use_code] : [], submitted: ymd8(pat.patent_submission_date) });
    for (const ex of row.exclusivity || []) add("exclusivity", ex.exclusivity_code, ymd8(ex.exclusivity_expiration_date), {});
  }
  return [...merged.values()].map(m => { m.products.sort(); m.date = m.expires; m.title = `${m.trade_name || m.ingredient || m.application} (${m.application}) ${m.kind} ${m.code} expires ${m.expires || "?"}`; return m; })
    .sort((a, b) => (a.expires || "9999").localeCompare(b.expires || "9999") || a.application.localeCompare(b.application));
}
async function obFetch(a) {
  const parts = [];
  if (a.application) { const [, n] = obApp(a.application); parts.push(`products.application_number:${n}`); }
  for (const t of L(a.trade_name)) parts.push(`products.brand_name:"${t.replace(/"/g, "")}"`);
  for (const t of L(a.ingredient)) parts.push(`products.active_ingredients.name:"${t.replace(/"/g, "")}"`);
  for (const t of L(a.company)) parts.push(`products.application_full_name:"${t.replace(/"/g, "")}"`);
  if (a.keyword) parts.push(`(products.brand_name:"${String(a.keyword).replace(/"/g, "")}"+OR+products.active_ingredients.name:"${String(a.keyword).replace(/"/g, "")}"+OR+products.application_full_name:"${String(a.keyword).replace(/"/g, "")}")`);
  if (!parts.length) throw new Error("give company, ingredient, trade_name, application, or keyword so the hosted Orange Book lookup stays within Worker limits");
  const search = parts.join("+AND+");
  const out = [];
  for (let skip = 0; skip < 1000; skip += 100) {
    const d = await (await fetchOk(`https://api.fda.gov/drug/orangebook.json?search=${search}&limit=100&skip=${skip}`, "openFDA Orange Book")).json();
    const rows = d?.results || [];
    out.push(...rows);
    if (rows.length < 100) break;
  }
  return obListings(out);
}
function obFilter(rows, a, loeMode) {
  const kinds = L(a.kind);
  if (kinds.some(k => !["patent", "exclusivity"].includes(k))) throw new Error("kind must be patent or exclusivity");
  const t0 = todayUTC();
  let lo = a.since || (a.include_expired || loeMode ? null : t0), hi = a.until || null;
  if (a.upcoming_days != null) { hi = isoDay(clamp(a.upcoming_days, 3650, 0, 0)); lo = lo && lo > t0 ? lo : t0; }
  const app = a.application ? obApp(a.application) : null;
  let out = rows.filter(r => {
    if (kinds.length && !kinds.includes(r.kind)) return false;
    if (app && (r.appl_no !== app[1] || (app[0] && r.appl_type !== app[0]))) return false;
    if (lo && (!r.expires || r.expires < lo)) return false;
    if (hi && (!r.expires || r.expires > hi)) return false;
    if (L(a.company).length && !anyIn(r.applicant, L(a.company))) return false;
    if (L(a.ingredient).length && !anyIn(r.ingredient, L(a.ingredient))) return false;
    if (L(a.trade_name).length && !anyIn(r.trade_name, L(a.trade_name))) return false;
    return true;
  });
  return dropExcluded(out, a.exclude, ["trade_name", "ingredient", "applicant"]);
}
function obLoe(rows) {
  const by = new Map();
  for (const r of rows) {
    const a = by.get(r.application) || { key: `loe:${r.appl_type}${r.appl_no}`, application: r.application, trade_name: r.trade_name, ingredient: r.ingredient,
      applicant: r.applicant, last_protection: null, last_protection_code: null, patents: 0, exclusivities: 0, url: r.url, source: OB_SOURCE, source_url: r.source_url };
    a[r.kind === "patent" ? "patents" : "exclusivities"]++;
    if (r.expires && (!a.last_protection || r.expires > a.last_protection)) { a.last_protection = r.expires; a.last_protection_code = `${r.kind} ${r.code}`; }
    by.set(r.application, a);
  }
  return [...by.values()].map(a => { a.date = a.last_protection; a.title = `${a.trade_name || a.ingredient} (${a.application}) last listed protection ${a.last_protection} (${a.last_protection_code})`; return a; })
    .sort((x, y) => (x.last_protection || "9999").localeCompare(y.last_protection || "9999"));
}

// ---- Purple Book monthly CSV (~0.5 MB).
const PB_DOWNLOADS = "https://purplebooksearch.fda.gov/index.cfm?event=downloads";
const PB_FILE = (y, m) => `https://www.accessdata.fda.gov/drugsatfda_docs/PurpleBook/${y}/purplebook-search-${m}-data-download.csv`;
const PB_PAGE = n => `https://purplebooksearch.fda.gov/index.cfm?blaNo=${n}&event=productdetails`;
const PB_SOURCE = "U.S. Food and Drug Administration, Purple Book database of licensed biological products (purplebooksearch.fda.gov); public domain";
const PB_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];
const PB_LINK = /https:\/\/www\.accessdata\.fda\.gov\/drugsatfda_docs\/PurpleBook\/(\d{4})\/purplebook-search-([A-Za-z]+)-data-download\.csv/g;
function parseCSV(text) {
  if (text.charCodeAt(0) === 65279) text = text.slice(1);
  const rows = []; let row = [], f = "", i = 0, q = false;
  while (i < text.length) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i += 2; continue; } q = false; i++; continue; } f += c; i++; continue; }
    if (c === '"') { q = true; i++; continue; }
    if (c === ",") { row.push(f); f = ""; i++; continue; }
    if (c === "\n" || c === "\r") { row.push(f); rows.push(row); row = []; f = ""; if (c === "\r" && text[i + 1] === "\n") i++; i++; continue; }
    f += c; i++;
  }
  if (f !== "" || row.length) { row.push(f); rows.push(row); }
  return rows;
}
function pbIso(d) { const t = Date.parse(d); return Number.isFinite(t) ? new Date(t).toISOString().slice(0, 10) : null; }
function pbParse(text) {
  const rows = parseCSV(text);
  const heads = rows.map((r, i) => r[0]?.trim() === "N/R/U" && r.includes("BLA Number") ? i : -1).filter(i => i >= 0);
  if (!heads.length) throw new Error("Purple Book CSV has no header row (format changed?)");
  const section = (h, end) => {
    const names = rows[h].map(c => c.trim()), out = [];
    for (let i = h + 1; i < end; i++) {
      if (!rows[i].some(c => String(c).trim())) continue;
      const d = Object.fromEntries(names.map((n, j) => [n, String(rows[i][j] || "").trim()]));
      if (d["BLA Number"]) out.push(d);
    }
    return out;
  };
  return { changes: heads.length > 1 ? section(heads[0], heads[1]) : [], products: section(heads[heads.length - 1], rows.length) };
}
function pbLicenses(tables) {
  const flags = {};
  for (const r of tables.changes) if (r["N/R/U"]) (flags[r["BLA Number"]] ||= new Set()).add(r["N/R/U"]);
  const by = {};
  for (const r of tables.products) (by[r["BLA Number"]] ||= []).push(r);
  const uniq = xs => [...new Set(xs.filter(x => x && x.toUpperCase() !== "N/A"))];
  const min = xs => xs.filter(Boolean).sort()[0] || null, max = xs => xs.filter(Boolean).sort().pop() || null;
  return Object.entries(by).map(([n, ps]) => {
    const g = k => ps.map(p => p[k] || "");
    const types = [...new Set(g("License Type").filter(Boolean))].sort();
    const lic = ps.filter(p => p.Licensure === "Licensed");
    const biosimilar = types.some(t => t.startsWith("351(k)"));
    const rec = { key: `pb:${n}`, bla: `BLA ${n}`, bla_no: n, applicant: uniq(g("Applicant"))[0] || null,
      proprietary_name: uniq(g("Proprietary Name")).join("; ") || null, proper_name: uniq(g("Proper Name")).join("; ") || null,
      license_types: types, pathway: biosimilar ? "351(k)" : "351(a)", biosimilar, interchangeable: types.includes("351(k) Interchangeable"),
      approved: min(g("Approval Date").map(pbIso)), interchangeable_approved: min(g("Inter. Approval Date").map(pbIso)),
      reference_product: uniq(g("Ref. Product Proprietary Name")).join("; ") || null, reference_proper_name: uniq(g("Ref. Product Proper Name")).join("; ") || null,
      licensure: lic.length ? "Licensed" : (uniq(g("Licensure")).join("; ") || null), products: lic.map(p => p["Product Number"]).sort(),
      marketing_status: [...new Set(lic.map(p => p["Marketing Status"]).filter(Boolean))], center: uniq(g("Center"))[0] || null,
      ref_exclusivity_expires: max(g("Ref. Product Exclusivity Exp. Date").map(pbIso)),
      interchangeable_exclusivity_expires: max(g("First Interchangeable Exclusivity Exp. Date").map(pbIso)),
      orphan_exclusivity_expires: max(g("Orphan Exclusivity Exp. Date").map(pbIso)),
      patent_list_provided: g("Patent List Provided").some(x => x.toUpperCase() === "YES"),
      monthly_flags: [...(flags[n] || [])].sort(), url: PB_PAGE(n), source: PB_SOURCE, source_url: PB_PAGE(n) };
    rec.date = rec.approved;
    rec.title = `${rec.proprietary_name || rec.proper_name} (${rec.bla}) ${rec.applicant || ""}`.trim();
    return rec;
  }).sort((a, b) => (b.approved || "").localeCompare(a.approved || ""));
}
async function pbAll() {
  return memoized("purple", 36e5, async () => {
    try { return await snapshot("purple-book.json"); } catch { /* live fallback */ }
    return cached("purple-v1", 86400, async () => {
      let urls = [];
      try {
        const html = await (await fetchOk(PB_DOWNLOADS, "FDA Purple Book downloads page")).text();
        let best = null;
        for (const m of html.matchAll(PB_LINK)) {
          const mon = m[2].toLowerCase(); if (!PB_MONTHS.includes(mon)) continue;
          const k = [+m[1], PB_MONTHS.indexOf(mon)];
          if (!best || k[0] > best[0] || (k[0] === best[0] && k[1] > best[1])) best = [k, m[0]];
        }
        if (best) urls = [best[1]];
      } catch { /* documented file pattern */ }
      if (!urls.length) {
        const d = new Date(); d.setUTCDate(1);
        for (let i = 0; i < 3; i++) { urls.push(PB_FILE(d.getUTCFullYear(), PB_MONTHS[d.getUTCMonth()][0].toUpperCase() + PB_MONTHS[d.getUTCMonth()].slice(1)), PB_FILE(d.getUTCFullYear(), PB_MONTHS[d.getUTCMonth()])); d.setUTCMonth(d.getUTCMonth() - 1); }
      }
      let err;
      for (const url of urls) {
        try {
          const text = await (await fetchOk(url, "FDA Purple Book CSV", 30000)).text();
          if (!/BLA Number/.test(text)) throw new Error("Purple Book download did not return the expected CSV");
          return { records: pbLicenses(pbParse(text)), as_of: todayUTC(), from: "live", url };
        } catch (e) { err = e; }
      }
      throw new Error(`could not download the Purple Book CSV (${err?.message || err})`);
    });
  });
}
function pbFilter(all, a) {
  const types = L(a.license_type);
  if (types.some(t => !["351(a)", "biosimilar", "interchangeable"].includes(t))) throw new Error("license_type must be 351(a), biosimilar, or interchangeable");
  const bla = a.application ? String(a.application).replace(/\D/g, "").padStart(6, "0") : null;
  let lo = a.since || null;
  if (a.recent_days != null) lo = isoDay(-clamp(a.recent_days, 36500, 0, 0));
  let out = all.filter(r => {
    if (!a.include_revoked && r.licensure !== "Licensed") return false;
    if (bla && r.bla_no !== bla) return false;
    if (types.length && !types.some(t => t === "351(a)" && !r.biosimilar || t === "biosimilar" && r.biosimilar || t === "interchangeable" && r.interchangeable)) return false;
    if (a.center && (r.center || "").toUpperCase() !== String(a.center).toUpperCase()) return false;
    if (lo && (!r.approved || r.approved < lo)) return false;
    if (a.until && (!r.approved || r.approved > a.until)) return false;
    if (a.monthly_changes && !r.monthly_flags.length) return false;
    if (L(a.company).length && !anyIn(r.applicant, L(a.company))) return false;
    if (L(a.product).length && !anyIn(`${r.proprietary_name || ""} ${r.proper_name || ""}`, L(a.product))) return false;
    if (L(a.reference).length && !anyIn(`${r.reference_product || ""} ${r.reference_proper_name || ""}`, L(a.reference))) return false;
    if (a.keyword && !anyIn(`${r.proprietary_name} ${r.proper_name} ${r.applicant} ${r.reference_product}`, [a.keyword])) return false;
    return true;
  });
  return dropExcluded(out, a.exclude, ["proprietary_name", "proper_name", "applicant", "reference_product"]);
}

// ---- Orphan designations: 8 MB HTML table; snapshot first, live POST fallback, 24 h cache.
const OOPD_URL = "https://www.accessdata.fda.gov/scripts/opdlisting/oopd/OOPD_Results.cfm";
const OOPD_PAGE = k => `https://www.accessdata.fda.gov/scripts/opdlisting/oopd/detailedIndex.cfm?cfgridkey=${k}`;
const OOPD_SOURCE = "U.S. FDA Office of Orphan Products Development, Orphan Drug Designations and Approvals database (accessdata.fda.gov/scripts/opdlisting/oopd); U.S. government work, public domain";
const OOPD_COLS = { generic: "Generic Name", trade: "Trade Name", designated: "Date Designated", designation: "Orphan Designation",
  status: "Orphan Designation Status", withdrawn: "Date Designation Withdrawn or Revoked", indication: "Approved Labeled Indication",
  approved: "Marketing Approval Date", excl_end: "Exclusivity End Date", excl_ind: "Exclusivity Protected Indication",
  sponsor: "Sponsor Company", city: "Sponsor City", state: "Sponsor State", country: "Sponsor Country", grid: "CF Grid Key" };
const cell = c => c.replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();
const mdY = d => { const m = /^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s*$/.exec(d || ""); return m ? `${m[3]}-${m[1].padStart(2, "0")}-${m[2].padStart(2, "0")}` : null; };
function oopdRecords(html) {
  const trs = [...html.matchAll(/<tr[^>]*>(.*?)<\/tr>/gis)].map(m => m[1]);
  if (!trs.length) throw new Error("FDA orphan designation table has no rows (format changed?)");
  const head = [...trs[0].matchAll(/<th[^>]*>(.*?)<\/th>/gis)].map(m => cell(m[1]));
  const idx = {};
  for (const [k, name] of Object.entries(OOPD_COLS)) {
    const hit = head.findIndex(h => h === name || (k === "excl_ind" && h.startsWith(name)));
    if (hit < 0 && k !== "city" && k !== "state") throw new Error(`FDA orphan designation table is missing column '${name}'`);
    if (hit >= 0) idx[k] = hit;
  }
  const by = new Map();
  for (const tr of trs.slice(1)) {
    const cells = [...tr.matchAll(/<td[^>]*>(.*?)<\/td>/gis)].map(m => cell(m[1]));
    if (cells.length < head.length) continue;
    const r = Object.fromEntries(Object.entries(idx).map(([k, i]) => [k, cells[i]]));
    const k = r.grid || `${r.generic}|${r.designated}|${r.designation}`;
    let rec = by.get(k);
    if (!rec) {
      const st = r.status || "";
      rec = { key: `oopd:${k}`, grid_key: r.grid || null, generic_name: r.generic || null, trade_names: [], designation: r.designation || null,
        designated_date: mdY(r.designated), status: st || null, approved: /Approved/.test(st), withdrawn: /Withdrawn|Revoked/.test(st),
        withdrawn_date: mdY(r.withdrawn), approvals: [], sponsor: r.sponsor || null,
        sponsor_location: [r.city, r.state, r.country].filter(Boolean).join(", ") || null, sponsor_country: r.country || null,
        url: r.grid ? OOPD_PAGE(r.grid) : null, source: OOPD_SOURCE, source_url: r.grid ? OOPD_PAGE(r.grid) : OOPD_URL };
      by.set(k, rec);
    }
    if (r.trade && !rec.trade_names.includes(r.trade)) rec.trade_names.push(r.trade);
    const ad = mdY(r.approved);
    if (ad || r.indication) {
      const a = { date: ad, indication: r.indication || null, exclusivity_end: mdY(r.excl_end), exclusivity_indication: r.excl_ind || null, trade_name: r.trade || null };
      if (!rec.approvals.some(x => x.date === a.date && x.indication === a.indication)) rec.approvals.push(a);
    }
  }
  return [...by.values()].map(rec => {
    rec.approvals.sort((a, b) => (b.date || "").localeCompare(a.date || ""));
    rec.trade_names.sort();
    rec.approval_dates = [...new Set(rec.approvals.map(a => a.date).filter(Boolean))].sort();
    rec.exclusivity_ends = [...new Set(rec.approvals.map(a => a.exclusivity_end).filter(Boolean))].sort();
    rec.latest_approval_date = rec.approval_dates.at(-1) || null;
    rec.state = rec.withdrawn ? "withdrawn" : rec.approved ? "approved" : "designated";
    rec.date = [rec.designated_date, rec.latest_approval_date, rec.withdrawn_date].filter(Boolean).sort().pop() || null;
    rec.title = `${rec.generic_name || "unnamed product"}: FDA orphan ${rec.state} for ${rec.designation || "?"} (${rec.sponsor || "?"})`;
    return rec;
  }).sort((a, b) => (b.date || "").localeCompare(a.date || ""));
}
async function oopdAll() {
  return memoized("oopd", 36e5, async () => {
    try { return await snapshot("orphan.json"); } catch { /* live */ }
    return cached("oopd-v1", 86400, async () => {
      const body = new URLSearchParams({ Product_name: "", sponsor_name: "", Designation: "", Designation_Start_Date: "01/01/1983",
        Designation_End_Date: new Date().toLocaleDateString("en-US"), Search_param: "DESDATE", Output_Format: "Excel",
        Sort_order: "Date_Reverse_Order", RecordsPerPage: "25", newSearch: "Run Search" });
      const r = await fetch(OOPD_URL, { method: "POST", headers: { "user-agent": UA, "content-type": "application/x-www-form-urlencoded" }, body, signal: AbortSignal.timeout(45000) });
      if (!r.ok) throw new Error("FDA orphan designation download HTTP " + r.status);
      const html = await r.text();
      if (!/<table/i.test(html) || !html.includes("Orphan Designation")) throw new Error("FDA orphan designation download did not return the expected table");
      return { records: oopdRecords(html), as_of: todayUTC(), from: "live" };
    });
  });
}

// ---- EMA JSON exports.
const EMA_MED = "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json";
const EMA_VAR = "https://www.ema.europa.eu/en/documents/report/medicines-output-post_authorisation_json-report_en.json";
const EMA_SOURCE = "European Medicines Agency (EMA), ema.europa.eu";
const emaIso = d => { const m = /^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s*$/.exec(d || ""); return m ? `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : null; };
const yes = v => ["yes", "true", "1"].includes(String(v || "").trim().toLowerCase());
async function emaMedicines() {
  return memoized("ema-med", 36e5, async () => {
    try { return await snapshot("ema-medicines.json"); } catch { /* live */ }
    return cached("ema-med-v1", 86400, async () => {
      const d = await (await fetchOk(EMA_MED, "EMA medicines export", 30000)).json();
      const rows = Array.isArray(d) ? d : d.data || [];
      const records = rows.map(r => {
        const n = { key: r.ema_product_number || r.name_of_medicine, product_number: r.ema_product_number || null, name: r.name_of_medicine || null,
          inn: r.international_non_proprietary_name_common_name || null, active_substance: r.active_substance || null, category: r.category || null,
          status: r.medicine_status || null, opinion_status: r.opinion_status || null, holder: r.marketing_authorisation_developer_applicant_holder || null,
          therapeutic_area: r.therapeutic_area_mesh || null, indication: (r.therapeutic_indication || "").trim().slice(0, 2000) || null,
          opinion_date: emaIso(r.opinion_adopted_date), ec_decision_date: emaIso(r.european_commission_decision_date),
          authorisation_date: emaIso(r.marketing_authorisation_date), orphan_medicine: yes(r.orphan_medicine), prime_priority_medicine: yes(r.prime_priority_medicine),
          url: r.medicine_url || null, source: EMA_SOURCE, source_url: r.medicine_url || EMA_MED };
        n.date = [n.opinion_date, n.ec_decision_date, n.authorisation_date, emaIso(r.refusal_of_marketing_authorisation_date), emaIso(r.withdrawal_of_application_date)].filter(Boolean).sort().pop() || null;
        n.title = n.name; return n;
      });
      return { records, as_of: todayUTC(), from: "live" };
    });
  });
}
async function emaVariations() {
  return memoized("ema-var", 36e5, async () => {
    try { return await snapshot("ema-indications.json"); } catch { /* live */ }
    return cached("ema-var-v1", 86400, async () => {
      const d = await (await fetchOk(EMA_VAR, "EMA post-authorisation export", 20000)).json();
      const rows = Array.isArray(d) ? d : d.data || [];
      const records = rows.map(r => {
        const st = low(r.post_authorisation_procedure_status), op = low(r.post_authorisation_opinion_status);
        const outcome = st.includes("withdrawn") ? "withdrawn" : op.startsWith("pos") ? "positive" : op.startsWith("neg") ? "negative" : (op || st || null);
        const url = (r.medicine_url || "").trim() || null;
        const n = { key: "emavar:" + (url ? url.replace(/\/$/, "").split("/").pop() : r.ema_product_number), name: r.name_of_medicine || null,
          inn: r.international_non_proprietary_name_common_name || null, active_substance: r.active_substance || null, category: r.category || null,
          holder: (r.marketing_authorisation_developer_applicant_holder || "").trim() || null, therapeutic_area: r.therapeutic_area_mesh || null,
          outcome, opinion_date: emaIso(r.post_authorisation_opinion_date), withdrawn_date: emaIso(r.withdrawal_of_application_date),
          orphan_medicine: yes(r.orphan_medicine), prime_priority_medicine: yes(r.prime_priority_medicine), url, source: EMA_SOURCE, source_url: url || EMA_VAR };
        n.date = n.withdrawn_date || n.opinion_date || emaIso(r.first_published_date);
        n.title = `${n.name || n.inn}: ${n.outcome || "post-authorisation procedure"} (${n.holder || "holder n/a"})`;
        return n;
      });
      return { records, as_of: todayUTC(), from: "live" };
    });
  });
}

// ---- Health Canada NOC: live tables are ~49 MB / ~280 MB parsed, so the hosted tool reads a published snapshot.
const HC_SOURCE = "Health Canada, Notice of Compliance Database (health-products.canada.ca/api/notice-of-compliance); contains information licensed under the Open Government Licence - Canada";
async function hcNocAll() {
  return memoized("hc-noc", 36e5, async () => {
    try { return await snapshot("hc-noc.json"); }
    catch { throw new Error("Health Canada Notices of Compliance need the hosted snapshot https://biocat.ai/data/hosted/hc-noc.json (the live NOC tables are ~49 MB and do not fit Worker memory). Self-host with: pip install biocatalystfeed"); }
  });
}

// ---- Licensing deals from 8-K Item 1.01 (UNVERIFIED regex extraction).
const DEAL_SOURCE = "U.S. SEC EDGAR 8-K filings, Item 1.01 (efts.sec.gov full-text search + www.sec.gov/Archives); public U.S. government data";
const DEAL_LABEL = "UNVERIFIED - terms extracted by regex from 8-K Item 1.01 text; may be incomplete or misread, and one filing can cover several agreements. Read the linked filing. Not investment advice.";
const SIC = new Set(["2833", "2834", "2835", "2836", "8731"]);
const DEAL_QS = ['"license agreement"', '"licence agreement"', '"collaboration agreement"', '"collaboration and license"', '"license and collaboration"', '"co-development"', '"option agreement"'];
const DEAL_RE = /licen[cs]e|collaborat|co-?development|co-?promotion|option agreement|research and development agreement/i;
const NON_DEAL = /settlement|credit agreement|loan agreement|securities purchase agreement|underwriting agreement|merger agreement|employment agreement|sales agreement|at[- ]the[- ]market|indenture|note purchase/i;
const MONEY = /(?:US\$|\$|USD\s*|EUR\s*|€|CHF\s*|£)\s?\d[\d,]*(?:\.\d+)?\s*(?:million|billion|thousand|M|B)?/g;
function item101(text) {
  const starts = [...text.matchAll(/Item\s+1\.01\b/gi)].map(m => m.index + m[0].length);
  let best = "";
  for (const s of starts) {
    const nxt = /Item\s+(?:1\.0[2-5]|2\.0\d|3\.0\d|4\.0\d|5\.0\d|6\.0\d|7\.01|8\.01|9\.01)\b/i.exec(text.slice(s + 20));
    const chunk = text.slice(s, nxt ? s + 20 + nxt.index : s + 30000);
    if (chunk.length > best.length) best = chunk;
  }
  return best.trim();
}
function sentences(t) { return t.split(/(?<=[.;])\s+(?=[A-Z("“])/).map(s => s.trim()).filter(Boolean); }
function extractTerms(t) {
  const upfront = [], equity = [], milestones = [], royalties = [], sharing = [];
  for (const s of sentences(t)) {
    const lowS = s.toLowerCase();
    if (/forward-looking|risks and uncertainties|private securities litigation reform/.test(lowS)) continue;
    const amounts = [...s.matchAll(MONEY)].map(m => m[0].replace(/\s+/g, " ").trim());
    if (!amounts.length && s.length < 40) continue;
    if (/upfront|up-front|up front/.test(lowS)) ( /shares|common stock|equity/.test(lowS) && !/cash/.test(lowS) ? equity : upfront).push({ amounts, text: s.slice(0, 500) });
    if (/milestone/.test(lowS)) milestones.push({ kind: /development/.test(lowS) ? "development" : /regulatory|approval/.test(lowS) ? "regulatory" : /commercial|sales/.test(lowS) ? "commercial" : "other", amounts, text: s.slice(0, 500) });
    if (/royalt/.test(lowS) && /\d|single|double|teen|percent|%/.test(lowS)) royalties.push({ rates: [...s.matchAll(/\d{1,2}(?:\.\d+)?\s*(?:%|percent)/gi)].map(m => m[0]), text: s.slice(0, 500) });
    if (/profit[- ]shar|cost[- ]shar|share (?:profits|costs)|split (?:profits|costs)/.test(lowS)) sharing.push({ text: s.slice(0, 500) });
  }
  return { upfront: upfront.slice(0, 4), equity_upfront: equity.slice(0, 3), milestones: milestones.slice(0, 8), royalties: royalties.slice(0, 4), profit_or_cost_sharing: sharing.slice(0, 3) };
}
function partnerOf(t) {
  const pats = [/agreement\b[^.]{0,200}?\bwith\s+([A-Z].{2,160}?)\s*\(/i, /between\s+(?:the Company|the Registrant)\s+and\s+([A-Z][^(),.]{2,120})/i];
  for (const rx of pats) { const m = rx.exec(t); if (m) return m[1].replace(/\s+/g, " ").trim().slice(0, 160); }
  return null;
}
const SEC_RETRY = new Set([429, 500, 502, 503, 504]);
const secPause = (ms) => globalThis.__BCF_TEST__ ? Promise.resolve() : new Promise(r => setTimeout(r, ms));
async function secFetch(url, accept) {
  let last = null;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const r = await fetch(url, { headers: { "user-agent": SEC_UA, ...(accept ? { accept } : {}) }, signal: AbortSignal.timeout(15000) });
      if (r.ok) return r;
      last = new Error("sec.gov HTTP " + r.status);
      if (!SEC_RETRY.has(r.status) || attempt === 2) throw last;
    } catch (e) {
      const msg = String(e && e.message || e);
      if (/^sec\.gov HTTP 4\d\d$/.test(msg) && msg !== "sec.gov HTTP 429") throw e;
      last = /^sec\.gov HTTP /.test(msg) ? e : new Error(`sec.gov unavailable (${e && e.name === "TimeoutError" ? "timed out" : "network error"})`);
      if (attempt === 2) throw last;
    }
    await secPause(250 * (attempt + 1));
  }
  throw last;
}
async function secJSON(url) { return (await secFetch(url, "application/json")).json(); }
async function secText(url) {
  const r = await secFetch(url);
  return (await r.text()).replace(/<(script|style)[\s\S]*?<\/\1>/gi, " ").replace(/<[^>]+>/g, " ").replace(/&nbsp;|&#160;/g, " ").replace(/&amp;/g, "&").replace(/\s+/g, " ");
}
function eftsUrl(q, since, until, ciks) {
  const p = new URLSearchParams({ q, forms: "8-K", dateRange: "custom", startdt: since, enddt: until });
  if (ciks) p.set("ciks", String(ciks).padStart(10, "0"));
  return `https://efts.sec.gov/LATEST/search-index?${p}`;
}
async function secSearchIndex(q, since, until, ciks) {
  const variants = [q], bare = String(q).replace(/"/g, "").trim();
  if (bare && bare !== q) variants.push(bare);
  let last;
  for (const qq of variants) {
    try { return await secJSON(eftsUrl(qq, since, until, ciks)); }
    catch (e) { last = e; }
  }
  throw last;
}
async function resolveDealCiks(company) {
  if (!company) return null;
  const s = String(company).trim();
  if (/^(?:cik)?\s*\d{1,10}$/i.test(s)) return s.replace(/\D/g, "").padStart(10, "0");
  if (!/^[A-Za-z][A-Za-z.\-]{0,5}$/.test(s)) return null;
  try {
    const d = await secJSON("https://www.sec.gov/files/company_tickers.json");
    const hit = Object.values(d || {}).find(v => String(v.ticker || "").toUpperCase() === s.toUpperCase());
    return hit ? String(hit.cik_str).padStart(10, "0") : null;
  } catch { return null; }
}

export function makeWave1Tools({ getJSON, ctSponsor }) {
  const pipeFrom = rows => {
    const active = new Set(["RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ENROLLING_BY_INVITATION"]);
    const count = key => Object.fromEntries([...rows.reduce((m, r) => m.set(r[key] || "N/A", (m.get(r[key] || "N/A") || 0) + 1), new Map())].sort((a, b) => b[1] - a[1]));
    return { total: rows.length, by_phase: count("phase"), by_status: count("status"),
      active: rows.filter(r => active.has(r.status)).map(r => ({ nct_id: r.nct_id, phase: r.phase, status: r.status, title: r.title, primary_completion_date: r.primary_completion, url: r.url, source_url: r.source_url }))
        .sort((a, b) => (a.primary_completion_date || "9999").localeCompare(b.primary_completion_date || "9999")) };
  };
  async function sponsorTrials(sponsor, max) {
    const q = new URLSearchParams({ format: "json", sort: "LastUpdatePostDate:desc", pageSize: String(clamp(max, 300, 100)), "query.spons": ctSponsor(sponsor),
      fields: "NCTId,BriefTitle,OverallStatus,Phase,LeadSponsorName,PrimaryCompletionDate,LastUpdatePostDate" });
    const d = await getJSON(`https://clinicaltrials.gov/api/v2/studies?${q}`);
    return (d?.studies || []).map(s => {
      const p = s.protocolSection || {}, id = p.identificationModule || {}, st = p.statusModule || {};
      return { nct_id: id.nctId, title: id.briefTitle, status: st.overallStatus, phase: (p.designModule?.phases || []).join("/") || null,
        sponsor: p.sponsorCollaboratorsModule?.leadSponsor?.name, primary_completion: st.primaryCompletionDateStruct?.date || null,
        url: `https://clinicaltrials.gov/study/${id.nctId}`, source_url: `https://clinicaltrials.gov/api/v2/studies/${id.nctId}` };
    });
  }

  return {
    sponsor_pipeline: {
      description: `Find a company's clinical trial pipeline, grouped by phase and status, with active trials ordered by primary completion date. Primary completion dates are sponsor-reported and often slip. ${PROV}`,
      inputSchema: { type: "object", properties: {
        sponsor: { type: "string", description: "Company name or ticker, e.g. 'Viking Therapeutics' or 'VKTX'." },
        max_records: { type: "integer", default: 100, maximum: 300, description: "Maximum trials to scan (1-300)." } }, required: ["sponsor"] },
      async run(a) {
        if (!a.sponsor) throw new Error("sponsor is required");
        const rows = await sponsorTrials(a.sponsor, a.max_records);
        return { sponsor: a.sponsor, ...pipeFrom(rows), caveat: "Primary completion dates are sponsor-reported and often slip." };
      } },
    company_profile: {
      description: `Inspect one company or ticker: trial pipeline, FDA applications and recent approvals, NIH grants, PubMed papers, and company-disclosed PDUFA date candidates from SEC 8-K filings. PDUFA dates are unverified and often move. Hosted profile skips preprint paging to stay within Worker limits. ${PROV}`,
      inputSchema: { type: "object", properties: {
        company: { type: "string", description: "Company name or ticker, e.g. 'Madrigal' or 'MDGL'." },
        recent_days: { type: "integer", default: 365, maximum: 1825, description: "Look-back window for recent FDA actions, grants, and papers." },
        basic: { type: "boolean", default: false, description: "If true, return trials and FDA only." } }, required: ["company"] },
      async run(a) {
        if (!a.company) throw new Error("company is required");
        const days = clamp(a.recent_days, 1825, 365), since = isoDay(-days);
        const trials = await sponsorTrials(a.company, 100);
        const pipe = pipeFrom(trials);
        const sponsor = String(a.company).replace(/["\\]/g, "").toUpperCase();
        let fda = { applications: 0, recent_submissions: [] };
        try {
          const d = await getJSON(`https://api.fda.gov/drug/drugsfda.json?search=sponsor_name:"${encodeURIComponent(sponsor)}"&limit=50`);
          const apps = d?.results || [];
          fda = { applications: apps.length, recent_submissions: apps.flatMap(r => (r.submissions || []).filter(x => ymd8(x.submission_status_date) >= since).slice(0, 3).map(x => ({
            application_number: r.application_number, brand_names: [...new Set((r.products || []).map(p => p.brand_name))],
            submission_type: x.submission_type, status: x.submission_status, date: ymd8(x.submission_status_date),
            url: `https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo=${String(r.application_number).replace(/\D/g, "")}`,
            source_url: `https://api.fda.gov/drug/drugsfda.json?search=application_number:${r.application_number}` }))).slice(0, 25) };
        } catch (e) { fda = { error: String(e.message || e) }; }
        const out = { company: a.company, as_of: todayUTC(), trials: { total: pipe.total, by_phase: pipe.by_phase, by_status: pipe.by_status, active: pipe.active.length, next_primary_completions: pipe.active.slice(0, 15) }, fda,
          sources: ["ClinicalTrials.gov API v2 (NLM)", "openFDA drug/drugsfda (FDA, CC0)"] };
        if (a.basic === true) return out;
        try {
          const g = await fetch("https://api.reporter.nih.gov/v2/projects/search", { method: "POST", headers: { "content-type": "application/json", "user-agent": UA },
            body: JSON.stringify({ criteria: { org_names: [a.company] }, offset: 0, limit: 10, sort_field: "award_notice_date", sort_order: "desc" }), signal: AbortSignal.timeout(15000) });
          const gd = g.ok ? await g.json() : { results: [] };
          out.grants = { org_grants_latest: (gd.results || []).map(r => ({ project_num: r.project_num, title: r.project_title, org_name: r.organization?.org_name, award_amount: r.award_amount, award_notice_date: (r.award_notice_date || "").slice(0, 10), url: `https://reporter.nih.gov/project-details/${r.appl_id}`, source_url: `https://api.reporter.nih.gov/v2/projects/search` })) };
          out.sources.push("NIH RePORTER API v2");
        } catch (e) { out.grants = { error: String(e.message || e) }; }
        try {
          const e = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils";
          const s = await getJSON(`${e}/esearch.fcgi?db=pubmed&retmode=json&retmax=10&tool=biocatalystfeed&email=contact@biocat.ai&term=${encodeURIComponent(`"${a.company}"[ad]`)}`);
          const ids = s?.esearchresult?.idlist || [];
          const m = ids.length ? await getJSON(`${e}/esummary.fcgi?db=pubmed&retmode=json&tool=biocatalystfeed&email=contact@biocat.ai&id=${ids.join(",")}`) : { result: {} };
          out.papers = { pubmed_affiliation: { total_since: +(s?.esearchresult?.count || 0), latest: ids.map(id => m.result[id]).filter(Boolean).map(r => ({ pmid: r.uid, title: r.title, journal: r.fulljournalname, pubdate: r.pubdate, url: `https://pubmed.ncbi.nlm.nih.gov/${r.uid}/`, source_url: `https://pubmed.ncbi.nlm.nih.gov/${r.uid}/` })) } };
          out.sources.push("PubMed E-utilities (NLM)");
        } catch (e) { out.papers = { error: String(e.message || e) }; }
        out.pdufa = "Company-disclosed PDUFA candidates are available from fda_decisions; FDA does not publish PDUFA dates.";
        return out;
      } },
    orange_book_protections: {
      description: `Find FDA Orange Book patent and exclusivity listings for a drug, applicant, or application, soonest expiry first. Listed patents are submitted by the applicant; FDA does not verify them, and generic entry can differ. Give at least one filter. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Applicant names."), ingredient: SA("Active ingredients."), trade_name: SA("Brand names."),
        application: { type: "string", description: "NDA/ANDA number, e.g. 'NDA 209637'." }, kind: SA("patent and/or exclusivity."),
        since: { type: "string" }, until: { type: "string" }, upcoming_days: { type: "integer" }, include_expired: { type: "boolean", default: false },
        keyword: { type: "string" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) { return obFilter(await obFetch(a), a, false).slice(0, clamp(a.max_results, 200, 50)); } },
    orange_book_loe: {
      description: `Track the last listed Orange Book protection for each matching application (loss-of-exclusivity date), soonest first. This is when no listed patent or exclusivity remains, not a forecast of generic launch. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Applicant names."), ingredient: SA("Active ingredients."), trade_name: SA("Brand names."),
        application: { type: "string" }, since: { type: "string" }, until: { type: "string" }, upcoming_days: { type: "integer" },
        keyword: { type: "string" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) { return obLoe(obFilter(await obFetch(a), { ...a, include_expired: false }, true)).slice(0, clamp(a.max_results, 200, 50)); } },
    purple_book_products: {
      description: `Find FDA Purple Book licensed biologics, one row per BLA, newest original approval first, including biosimilars and interchangeables. FDA lists exclusivity only where it has made a determination. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Applicant names."), product: SA("Proprietary or proper names."), reference: SA("Reference product names."),
        license_type: SA("351(a), biosimilar, interchangeable."), application: { type: "string" }, center: { type: "string" },
        since: { type: "string" }, until: { type: "string" }, recent_days: { type: "integer" }, monthly_changes: { type: "boolean" },
        include_revoked: { type: "boolean", default: false }, keyword: { type: "string" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) { const d = await pbAll(); return pbFilter(d.records, a).slice(0, clamp(a.max_results, 200, 50)); } },
    purple_book_exclusivity: {
      description: `Track biologic exclusivity expiry dates listed in the FDA Purple Book, soonest first: reference-product, first-interchangeable, and orphan. Blank dates mean FDA has not published a determination. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Applicant names."), product: SA("Product names."), kind: SA("reference, first_interchangeable, orphan."),
        since: { type: "string" }, until: { type: "string" }, upcoming_days: { type: "integer" }, include_expired: { type: "boolean", default: false },
        keyword: { type: "string" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const kinds = L(a.kind); if (kinds.some(k => !["reference", "first_interchangeable", "orphan"].includes(k))) throw new Error("kind must be reference, first_interchangeable, or orphan");
        const t0 = todayUTC(); let lo = a.since || (a.include_expired ? null : t0), hi = a.until || null;
        if (a.upcoming_days != null) { hi = isoDay(clamp(a.upcoming_days, 3650, 0, 0)); lo = lo && lo > t0 ? lo : t0; }
        const field = { reference: "ref_exclusivity_expires", first_interchangeable: "interchangeable_exclusivity_expires", orphan: "orphan_exclusivity_expires" };
        const rows = pbFilter((await pbAll()).records, { ...a, include_revoked: true });
        const out = [];
        for (const r of rows) for (const [k, f] of Object.entries(field)) {
          const exp = r[f]; if (!exp || (kinds.length && !kinds.includes(k)) || (lo && exp < lo) || (hi && exp > hi)) continue;
          out.push({ key: `pbx:${r.bla_no}:${k}`, kind: k, expires: exp, bla: r.bla, proprietary_name: r.proprietary_name, proper_name: r.proper_name, applicant: r.applicant,
            license_types: r.license_types, reference_product: r.reference_product, licensure: r.licensure, url: r.url, source: PB_SOURCE, source_url: r.source_url, date: exp,
            title: `${r.proprietary_name || r.proper_name} (${r.bla}) ${k} exclusivity expires ${exp}` });
        }
        return dropExcluded(out, a.exclude, ["proprietary_name", "proper_name", "applicant"]).sort((x, y) => x.expires.localeCompare(y.expires)).slice(0, clamp(a.max_results, 200, 50));
      } },
    purple_book_biosimilar_landscape: {
      description: `Compare each Purple Book reference biologic with its licensed biosimilars and interchangeables, including the listed reference exclusivity date. Launch timing also depends on patents and settlements. ${PROV}`,
      inputSchema: { type: "object", properties: { reference: SA("Reference products."), company: SA("Applicant names."), keyword: { type: "string" },
        include_unchallenged: { type: "boolean", default: false }, max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const rows = pbFilter((await pbAll()).records, { include_revoked: false });
        const core = n => String(n || "").trim().toLowerCase().replace(/-[a-z]{4}$/, "");
        const orig = {}, groups = {};
        for (const r of rows) { if (!r.biosimilar) (orig[core(r.proper_name)] ||= []).push(r); }
        for (const r of rows) { if (r.biosimilar) (groups[core(r.reference_proper_name || r.proper_name)] ||= []).push(r); }
        const t0 = todayUTC(), out = [];
        for (const [k, bs] of Object.entries(groups)) {
          const refs = orig[k] || [];
          const refName = [...new Set(bs.map(b => b.reference_product).filter(Boolean))].join("; ") || null;
          if (L(a.reference).length && !anyIn(`${refName || ""} ${k}`, L(a.reference))) continue;
          if (L(a.company).length && !anyIn([...refs, ...bs].map(x => x.applicant).join(" "), L(a.company))) continue;
          if (a.keyword && !anyIn(`${refName} ${k} ${bs.map(b => b.proprietary_name).join(" ")}`, [a.keyword])) continue;
          const rex = refs.map(o => o.ref_exclusivity_expires).filter(Boolean).sort().pop() || null;
          const sorted = bs.slice().sort((x, y) => (x.approved || "").localeCompare(y.approved || ""));
          out.push({ key: `pbl:${k}`, reference_product: refName, reference_proper_name: k, reference_blas: refs.map(o => o.bla),
            reference_applicant: [...new Set(refs.map(o => o.applicant).filter(Boolean))].join("; ") || null, reference_exclusivity_expires: rex,
            reference_exclusivity_expired: !!(rex && rex < t0), biosimilars: sorted.length, interchangeables: sorted.filter(b => b.interchangeable).length,
            first_biosimilar_approved: sorted[0]?.approved || null, latest_biosimilar_approved: sorted.at(-1)?.approved || null,
            products: sorted.map(b => ({ bla: b.bla, name: b.proprietary_name, applicant: b.applicant, approved: b.approved, interchangeable: b.interchangeable, url: b.url })),
            url: refs[0]?.url || sorted[0]?.url, source: PB_SOURCE, source_url: refs[0]?.url || sorted[0]?.url,
            title: `${refName || k}: ${sorted.length} biosimilar(s)` });
        }
        return out.sort((x, y) => y.biosimilars - x.biosimilars).slice(0, clamp(a.max_results, 200, 50));
      } },
    orphan_designations: {
      description: `Find FDA orphan drug designations, newest first, with sponsor, designated condition, and any later orphan approval. A designation is not an approval. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Sponsor names."), product: SA("Generic or trade names."), condition: SA("Designated conditions."),
        status: SA("designated, approved, withdrawn."), country: SA("Sponsor countries."), since: { type: "string" }, until: { type: "string" },
        recent_days: { type: "integer" }, date_by: { type: "string", enum: ["designated", "approved", "withdrawn", "any"], default: "designated" },
        keyword: { type: "string" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const sts = L(a.status).map(low); if (sts.some(s => !["designated", "approved", "withdrawn"].includes(s))) throw new Error("status must be designated, approved, or withdrawn");
        const dateBy = a.date_by || "designated"; if (!["designated", "approved", "withdrawn", "any"].includes(dateBy)) throw new Error("date_by must be designated, approved, withdrawn, or any");
        let since = a.since || null; if (a.recent_days != null) since = isoDay(-clamp(a.recent_days, 16000, 0, 0));
        const field = { designated: "designated_date", approved: "latest_approval_date", withdrawn: "withdrawn_date", any: "date" }[dateBy];
        let out = (await oopdAll()).records.filter(r => {
          const d = r[field];
          if ((since || a.until) && !d) return false;
          if (since && d < since) return false;
          if (a.until && d > a.until) return false;
          if (sts.length && !sts.includes(r.state) && !(sts.includes("approved") && r.approved)) return false;
          if (L(a.company).length && !anyIn(r.sponsor, L(a.company))) return false;
          if (L(a.product).length && !anyIn([r.generic_name, ...r.trade_names], L(a.product))) return false;
          if (L(a.condition).length && !anyIn([r.designation, ...r.approvals.map(x => x.indication)], L(a.condition))) return false;
          if (L(a.country).length && !anyIn(r.sponsor_country, L(a.country))) return false;
          if (a.keyword && !anyIn([r.generic_name, r.designation, r.sponsor, ...r.trade_names], [a.keyword])) return false;
          return true;
        });
        return dropExcluded(out, a.exclude, ["generic_name", "trade_names", "designation", "sponsor"]).slice(0, clamp(a.max_results, 200, 50));
      } },
    orphan_exclusivity: {
      description: `Track orphan-drug exclusivity end dates (7 years from an orphan approval), soonest first. Generic or biosimilar entry also depends on patents and other exclusivities. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Sponsor names."), product: SA("Generic or trade names."), since: { type: "string" }, until: { type: "string" },
        upcoming_days: { type: "integer" }, include_expired: { type: "boolean", default: false }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const t0 = todayUTC(); let since = a.since || (a.include_expired ? null : t0), until = a.until || null;
        if (a.upcoming_days != null) { until = isoDay(clamp(a.upcoming_days, 3650, 0, 0)); since = since && since > t0 ? since : t0; }
        const out = [];
        for (const r of (await oopdAll()).records) {
          if (L(a.company).length && !anyIn(r.sponsor, L(a.company))) continue;
          if (L(a.product).length && !anyIn([r.generic_name, ...r.trade_names], L(a.product))) continue;
          for (const ap of r.approvals) {
            const e = ap.exclusivity_end; if (!e || (since && e < since) || (until && e > until)) continue;
            out.push({ key: `${r.key}:${ap.date}`, exclusivity_end: e, approval_date: ap.date, generic_name: r.generic_name, trade_name: ap.trade_name, sponsor: r.sponsor,
              protected_indication: ap.exclusivity_indication || ap.indication, designation: r.designation, url: r.url, source: OOPD_SOURCE, source_url: r.source_url, date: e,
              title: `${ap.trade_name || r.generic_name} orphan exclusivity ends ${e}` });
          }
        }
        return dropExcluded(out, a.exclude, ["generic_name", "trade_name", "sponsor"]).sort((x, y) => x.exclusivity_end.localeCompare(y.exclusivity_end)).slice(0, clamp(a.max_results, 200, 50));
      } },
    ema_medicines: {
      description: `Find EU centrally authorised medicines and their latest EMA event: CHMP opinion, Commission decision, refusal, withdrawal, or suspension. A CHMP opinion is a recommendation; the European Commission decides. Cite EMA as the source. ${PROV}`,
      inputSchema: { type: "object", properties: { holder: SA("Marketing authorisation holders."), drug: SA("Name, INN, or substance."), keyword: { type: "string" },
        status: SA("Opinion, Authorised, Refused, Withdrawn, Suspended."), since: { type: "string" }, until: { type: "string" },
        orphan: { type: "boolean" }, prime: { type: "boolean" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const status = L(a.status).map(low);
        let out = (await emaMedicines()).records.filter(n => {
          if ((n.category || "").toLowerCase() !== "human") return false;
          if (L(a.holder).length && !anyIn(n.holder, L(a.holder))) return false;
          if (L(a.drug).length && !L(a.drug).some(x => anyIn(`${n.name} ${n.inn} ${n.active_substance}`, [x]))) return false;
          if (a.keyword && !anyIn(`${n.name} ${n.inn} ${n.therapeutic_area} ${n.indication}`, [a.keyword])) return false;
          if (status.length && !status.includes(low(n.status))) return false;
          if (a.orphan && !n.orphan_medicine) return false;
          if (a.prime && !n.prime_priority_medicine) return false;
          if (a.since && !(n.date && n.date >= a.since)) return false;
          if (a.until && !(n.date && n.date <= a.until)) return false;
          return true;
        }).sort((x, y) => (y.date || "").localeCompare(x.date || ""));
        return dropExcluded(out, a.exclude, ["name", "inn", "therapeutic_area", "indication"]).slice(0, clamp(a.max_results, 200, 50));
      } },
    ema_indication_extensions: {
      description: `Track EU extension-of-indication procedures: CHMP opinions on new uses for authorised medicines, and withdrawn applications. A CHMP opinion is a recommendation; the European Commission decides later. Cite EMA as the source. ${PROV}`,
      inputSchema: { type: "object", properties: { holder: SA("Holders."), drug: SA("Name, INN, or substance."), keyword: { type: "string" },
        outcome: SA("positive, negative, withdrawn."), since: { type: "string" }, until: { type: "string" }, recent_days: { type: "integer" },
        orphan: { type: "boolean" }, exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const outs = L(a.outcome).map(low); let since = a.since || null;
        if (a.recent_days != null) since = isoDay(-clamp(a.recent_days, 16000, 0, 0));
        let out = (await emaVariations()).records.filter(n => {
          if ((n.category || "").toLowerCase() !== "human") return false;
          if (L(a.holder).length && !anyIn(n.holder, L(a.holder))) return false;
          if (L(a.drug).length && !L(a.drug).some(x => anyIn(`${n.name} ${n.inn} ${n.active_substance}`, [x]))) return false;
          if (a.keyword && !anyIn(`${n.name} ${n.inn} ${n.therapeutic_area} ${n.holder}`, [a.keyword])) return false;
          if (outs.length && !outs.includes(n.outcome)) return false;
          if (a.orphan && !n.orphan_medicine) return false;
          if (since && !(n.date && n.date >= since)) return false;
          if (a.until && !(n.date && n.date <= a.until)) return false;
          return true;
        }).sort((x, y) => (y.date || "").localeCompare(x.date || ""));
        return dropExcluded(out, a.exclude, ["name", "inn", "holder"]).slice(0, clamp(a.max_results, 200, 50));
      } },
    health_canada_notices: {
      description: `Find Health Canada Notices of Compliance (Canadian drug and biologic approvals), newest first, including new active substances, priority reviews, and NOC/c. Administrative and veterinary notices are hidden unless asked for. Hosted data comes from a published snapshot of the NOC tables. ${PROV}`,
      inputSchema: { type: "object", properties: { company: SA("Manufacturers."), ingredient: SA("Medicinal ingredients."), brand: SA("Brand names."),
        submission: SA("NDS, SNDS, ANDS, SANDS."), new_active_substance: { type: "boolean" }, with_conditions: { type: "boolean" }, priority: { type: "boolean" },
        since: { type: "string" }, until: { type: "string" }, recent_days: { type: "integer" }, keyword: { type: "string" },
        include_admin: { type: "boolean", default: false }, include_veterinary: { type: "boolean", default: false },
        exclude: SA("Drop matching rows."), max_results: { type: "integer", default: 50, maximum: 200 } } },
      async run(a) {
        const subs = L(a.submission).map(s => s.toUpperCase());
        if (subs.some(s => !["NDS", "SNDS", "ANDS", "SANDS"].includes(s))) throw new Error("submission must be NDS, SNDS, ANDS, or SANDS");
        let since = a.since || null; if (a.recent_days != null) since = isoDay(-clamp(a.recent_days, 11000, 0, 0));
        let out = (await hcNocAll()).records.filter(r => {
          if (since && (r.date || "") < since) return false;
          if (a.until && (r.date || "") > a.until) return false;
          if (subs.length && !subs.includes(r.submission)) return false;
          if (!a.include_admin && r.administrative) return false;
          if (!a.include_veterinary && r.product_type === "Veterinary") return false;
          if (a.new_active_substance && !r.new_active_substance) return false;
          if (a.with_conditions && !r.with_conditions) return false;
          if (a.priority && !r.priority) return false;
          if (L(a.company).length && !anyIn(r.manufacturer, L(a.company))) return false;
          if (L(a.ingredient).length && !anyIn(r.ingredients, L(a.ingredient))) return false;
          if (L(a.brand).length && !anyIn(r.brand_names, L(a.brand))) return false;
          if (a.keyword && !anyIn([...(r.brand_names || []), ...(r.ingredients || []), r.manufacturer, r.reason], [a.keyword])) return false;
          return true;
        });
        return dropExcluded(out, a.exclude, ["brand_names", "ingredients", "manufacturer", "reason"]).slice(0, clamp(a.max_results, 200, 50)).map(r => ({ ...r, source: r.source || HC_SOURCE, source_url: r.url }));
      } },
    licensing_deal_terms: {
      description: `Find licensing and collaboration deal terms disclosed in biotech and pharma SEC 8-K Item 1.01 filings: counterparty, upfront, milestone, and royalty snippets where the filing states them. Terms are unverified regex extracts; read the linked filing. ${PROV}`,
      inputSchema: { type: "object", properties: { company: { type: "string", description: "Issuer ticker, CIK, or name." }, partner: { type: "string" }, keyword: { type: "string" },
        days: { type: "integer", default: 90, maximum: 365 }, since: { type: "string" }, until: { type: "string" }, with_terms_only: { type: "boolean", default: false },
        max_records: { type: "integer", default: 15, maximum: 25 }, max_docs: { type: "integer", default: 8, maximum: 10 } } },
      async run(a) {
        const until = a.until || todayUTC();
        const since = a.since || isoDay(-clamp(a.days, 365, 90));
        const maxDocs = clamp(a.max_docs, 10, 8), maxRec = clamp(a.max_records, 25, 15);
        const seen = new Set(), cands = [];
        const ciks = await resolveDealCiks(a.company);
        const takeHits = (d) => {
          for (const h of d?.hits?.hits || []) {
            const src = h._source || {}, adsh = src.adsh || String(h._id || "").split(":")[0];
            if (!adsh || seen.has(adsh)) continue;
            seen.add(adsh);
            if (!(src.items || []).includes("1.01")) continue;
            if (!SIC.has(String((src.sics || [""])[0]))) continue;
            if (a.company && !low((src.display_names || []).join(" ")).includes(low(a.company))) continue;
            cands.push({ h, src, adsh });
          }
        };
        // Bare calls ({days} only) search EDGAR with the deal phrases alone. A single SEC 5xx used to fail the
        // whole tool; retry, fall back to an unquoted / combined query, and keep going if one phrase fails.
        let searched = 0;
        for (const q of DEAL_QS) {
          if (searched) await secPause(200);
          try { takeHits(await secSearchIndex(q, since, until, ciks)); searched++; }
          catch { /* keep other phrases; fallback below if every phrase fails */ }
        }
        if (!searched) {
          try { takeHits(await secSearchIndex(DEAL_QS.join(" OR "), since, until, ciks)); searched++; }
          catch { throw new Error("SEC EDGAR full-text search is temporarily unavailable; try again later"); }
        }
        cands.sort((x, y) => (y.src.file_date || "").localeCompare(x.src.file_date || ""));
        const out = [];
        for (const c of cands.slice(0, maxDocs)) {
          const [adsh, fn] = String(c.h._id || "").split(":");
          const cik = String(+(c.src.ciks || [0])[0]);
          const url = `https://www.sec.gov/Archives/edgar/data/${cik}/${adsh.replace(/-/g, "")}/${fn}`;
          let text; try { text = await secText(url); } catch { continue; }
          const t = item101(text); if (!t || !DEAL_RE.test(t)) continue;
          if (/settlement/i.test(t.slice(0, 600))) continue;
          if (NON_DEAL.test(t.slice(0, 1200)) && !/licen[cs]e agreement|collaboration agreement/i.test(t)) continue;
          const terms = extractTerms(t), partner = partnerOf(t);
          const dn = (c.src.display_names || [""])[0], company = dn.replace(/\s*\(.*$/, "").trim();
          const rec = { key: `deal:${c.adsh}`, accession: c.adsh, company, ticker: (/\(([A-Z.\-]{1,6})(?:,\s*[A-Z.\-]{1,6})*\)\s*\(CIK/.exec(dn) || [])[1] || null,
            cik: cik.padStart(10, "0"), filed: c.src.file_date, partner, agreement_type: /collaborat/i.test(t) && /licen/i.test(t) ? "collaboration_and_license" : /licen/i.test(t) ? "license" : /collaborat/i.test(t) ? "collaboration" : "other",
            ...terms, item_101_excerpt: t.slice(0, 700), label: DEAL_LABEL, url, source: DEAL_SOURCE, source_url: url, date: c.src.file_date,
            title: `${company} 8-K ${c.src.file_date}${partner ? " with " + partner : ""}` };
          if (a.partner && !low((rec.partner || "") + " " + rec.item_101_excerpt).includes(low(a.partner))) continue;
          if (a.keyword && !low(`${rec.company} ${rec.partner} ${rec.item_101_excerpt}`).includes(low(a.keyword))) continue;
          if (a.with_terms_only && !(rec.upfront.length || rec.milestones.length || rec.royalties.length)) continue;
          out.push(rec);
          if (out.length >= maxRec) break;
        }
        return out;
      } },
  };
}
