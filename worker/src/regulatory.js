const __name = (target, value) => target;
var UA2 = "BioCatalystFeed-hosted (+https://github.com/biocatalystfeed/biocatalystfeed; contact@biocat.ai)";
var DAY = 864e5;
var clampN = /* @__PURE__ */ __name((n, hi, d, lo = 1) => Math.max(lo, Math.min(Number.isFinite(+n) ? Math.floor(+n) : d, hi)), "clampN");
var L = /* @__PURE__ */ __name((x) => x == null || x === "" ? [] : Array.isArray(x) ? x.filter((v) => v != null && v !== "").map(String) : [String(x)], "L");
var low = /* @__PURE__ */ __name((s) => String(s ?? "").toLowerCase(), "low");
var anyIn = /* @__PURE__ */ __name((hay, terms) => {
  const h = low(Array.isArray(hay) ? hay.join(" ") : hay);
  return terms.some((t) => h.includes(low(t)));
}, "anyIn");
var dropExcluded = /* @__PURE__ */ __name((rows, ex, fields) => {
  const e = L(ex);
  return e.length ? rows.filter((r) => !anyIn(fields.map((f) => r[f] ?? "").join(" "), e)) : rows;
}, "dropExcluded");
var sinceFrom = /* @__PURE__ */ __name((since, recentDays, today) => {
  if (recentDays == null) return since || null;
  const lo = new Date(Date.parse(today) - clampN(recentDays, 16e3, 0, 0) * DAY).toISOString().slice(0, 10);
  return since && since > lo ? since : lo;
}, "sinceFrom");
var todayUTC = /* @__PURE__ */ __name(() => (/* @__PURE__ */ new Date()).toISOString().slice(0, 10), "todayUTC");
async function fetchOk(url, what, timeout = 2e4) {
  let r;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      r = await fetch(url, { headers: { "user-agent": UA2 }, signal: AbortSignal.timeout(timeout) });
    } catch (e) {
      throw new Error(what + " unavailable (" + (e.name === "TimeoutError" ? "timed out" : "network error") + "); try again later");
    }
    if (r.ok) return r;
    if (![429, 500, 502, 503, 504].includes(r.status) || attempt) break;
    await new Promise((s) => setTimeout(s, 1500));
  }
  throw new Error(what + " HTTP " + r.status + (r.status === 429 ? " (rate limited upstream; try again later)" : ""));
}
__name(fetchOk, "fetchOk");
async function cached(key, ttlSec, compute) {
  const cache = globalThis.caches?.default;
  const req = new Request("https://bcf-hosted-cache.invalid/" + key);
  if (cache) {
    const hit2 = await cache.match(req);
    if (hit2) return hit2.json();
  }
  const val = await compute();
  if (cache) await cache.put(req, new Response(JSON.stringify(val), { headers: { "content-type": "application/json", "cache-control": "public, max-age=" + ttlSec } }));
  return val;
}
__name(cached, "cached");
var SNAP_BASE = "https://biocat.ai/data/hosted/";
var snapUrl = (name) => ((globalThis.__BCF_SNAP || SNAP_BASE).replace(/\/?$/, "/") + name);
var memo = /* @__PURE__ */ new Map();
async function memoized(key, ttlMs, load) {
  const m = memo.get(key);
  if (m && Date.now() - m.t < ttlMs) return m.v;
  const v = await load();
  memo.set(key, { t: Date.now(), v });
  return v;
}
__name(memoized, "memoized");
async function snapshot(name) {
  const r = await fetch(snapUrl(name), { headers: { "user-agent": UA2 }, cf: { cacheTtl: 3600, cacheEverything: true }, signal: AbortSignal.timeout(15e3) });
  if (!r.ok) throw new Error("snapshot " + name + " HTTP " + r.status);
  const d = await r.json();
  if (!Array.isArray(d.records) || !d.records.length) throw new Error("snapshot " + name + " is empty");
  return { records: d.records, as_of: d.generated_at || null, from: "snapshot" };
}
__name(snapshot, "snapshot");
function parseCSV(text) {
  if (text.charCodeAt(0) === 65279) text = text.slice(1);
  text = text.replace(/^\s+/, "");
  const rows = [];
  let row = [], f = "", i = 0, q = false;
  const n = text.length;
  while (i < n) {
    const c = text[i];
    if (q) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          f += '"';
          i += 2;
          continue;
        }
        q = false;
        i++;
        continue;
      }
      const j2 = text.indexOf('"', i);
      if (j2 < 0) {
        f += text.slice(i);
        break;
      }
      f += text.slice(i, j2);
      i = j2;
      continue;
    }
    if (c === '"') {
      q = true;
      i++;
      continue;
    }
    if (c === ",") {
      row.push(f);
      f = "";
      i++;
      continue;
    }
    if (c === "\n" || c === "\r") {
      row.push(f);
      rows.push(row);
      row = [];
      f = "";
      if (c === "\r" && text[i + 1] === "\n") i++;
      i++;
      continue;
    }
    let j = i;
    while (j < n && text[j] !== "," && text[j] !== "\n" && text[j] !== "\r" && text[j] !== '"') j++;
    f += text.slice(i, j);
    i = j;
  }
  if (f !== "" || row.length) {
    row.push(f);
    rows.push(row);
  }
  if (!rows.length) return [];
  const head = rows[0].map((h) => h.trim());
  const out = [];
  for (let k = 1; k < rows.length; k++) {
    const r = rows[k];
    if (r.length === 1 && !r[0]) continue;
    const o = {};
    for (let c = 0; c < head.length; c++) if (head[c]) o[head[c]] = (r[c] || "").trim();
    out.push(o);
  }
  return out;
}
__name(parseCSV, "parseCSV");
var REMS_BASE = "https://www.accessdata.fda.gov/scripts/cder/rems/index.cfm?event=";
var REMS_FILES = { all: "csvAllRems", released: "csvReleasedReportRems", products: "csvRemsProduct", versions: "csvModification" };
var REMS_NEEDS = { all: ["REMSID", "Drug Name"], released: ["REMSID", "Date REMS released"], products: ["REMSID", "Application_Number", "Approval_Date"], versions: ["REMSID", "Version_Date", "Released_Flag", "Current_Approved_Flag"] };
var REMS_PAGE = /* @__PURE__ */ __name((i) => "https://www.accessdata.fda.gov/scripts/cder/rems/index.cfm?event=IndvRemsDetails.page&REMS=" + i, "REMS_PAGE");
var REMS_SOURCE = "U.S. FDA, CDER, REMS@FDA (accessdata.fda.gov/scripts/cder/rems); U.S. government work, public domain";
var REMS_CAVEAT = "A REMS is a safety program, not an approval; FDA publishes no sponsor field and warns that its active/inactive flag in the historical file is inaccurate (state here prefers the released-REMS list). Check FDA before relying on it.";
var REMS_ELEMENTS = { Medication_Guide_Flag: "medication_guide", Communication_Plan_Flag: "communication_plan", Elements_to_Assure_Safe_Use_Flag: "etasu", Implementation_System_Flag: "implementation_system", Prescriber_Certification_Flag: "prescriber_certification", Dispenser_Certification_Flag: "dispenser_certification", Patient_Enrollment_Flag: "patient_enrollment", Prescriber_Training_Flag: "prescriber_training" };
var REMS_STATES = ["active", "inactive", "released"];
var REMS_DATE_BY = ["any", "approved", "modified", "released"];
var mdy = /* @__PURE__ */ __name((d) => {
  const m = /^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s*$/.exec(d || "");
  return m ? m[3] + "-" + m[1].padStart(2, "0") + "-" + m[2].padStart(2, "0") : null;
}, "mdy");
var cleanText = /* @__PURE__ */ __name((s, n = 400) => {
  s = String(s || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
  return s.length > n ? s.slice(0, n).trimEnd() + "..." : s || null;
}, "cleanText");
function remsRecords(t) {
  const prods = {}, vers = {}, rel = {};
  for (const r of t.products) (prods[r.REMSID] ||= []).push(r);
  for (const r of t.versions) (vers[r.REMSID] ||= []).push(r);
  for (const r of t.released) rel[r.REMSID] = r;
  const out = [];
  for (const a of t.all) {
    const i = a.REMSID;
    if (!i) continue;
    const ps = (prods[i] || []).map((p) => ({
      trade_name: p.Trade_Name || null,
      established_name: p.Established_Name || null,
      dosage_form: p.Dosage_Form || null,
      application: ((p.Application_Type || "") + " " + String(p.Application_Number || "").trim().replace(/^[\x60']+/, "").trim()).trim() || null,
      approved: mdy(p.Approval_Date),
      withdrawn: mdy(p.Withdrawal_Date)
    }));
    const vs = (vers[i] || []).slice().sort((x, y) => ((mdy(x.Version_Date) || "") + "|" + (x.VersionID || "")).localeCompare((mdy(y.Version_Date) || "") + "|" + (y.VersionID || "")));
    const cur = [...vs].reverse().find((v) => v.Current_Approved_Flag === "1") || vs[vs.length - 1] || null;
    const latest = vs.length ? mdy(vs[vs.length - 1].Version_Date) : null;
    const elements = Object.entries(REMS_ELEMENTS).filter(([c]) => cur && cur[c] === "1").map(([, n]) => n);
    const rr = rel[i];
    const released = rr ? mdy(rr["Date REMS released"]) : null;
    const pa = ps.map((p) => p.approved).filter(Boolean).sort();
    const approved = rr && mdy(rr["Date REMS approved"]) || pa[0] || (vs.length ? mdy(vs[0].Version_Date) : null);
    const state = rr ? "released" : a.Inactive_Flag === "Inactive" ? "inactive" : "active";
    const name = a["Drug Name"];
    const rec = {
      key: "rems:" + i,
      rems_id: i,
      name,
      shared_system: low(a["REMS Shared System"]) === "yes",
      website: a.Website || null,
      state,
      approved_date: approved,
      released_date: released,
      latest_version_date: latest,
      version_count: vs.length,
      elements,
      goals: cur ? cleanText(cur.REMS_Goals) : null,
      products: ps,
      product_count: ps.length,
      withdrawn_products: ps.filter((p) => p.withdrawn).length,
      applications: [...new Set(ps.map((p) => p.application).filter(Boolean))].sort(),
      url: REMS_PAGE(i),
      source: REMS_SOURCE
    };
    rec.date = [latest, released, approved].filter(Boolean).sort().pop() || null;
    const what = state === "released" ? "released" : latest && latest === rec.date && approved !== latest ? "modified" : "approved";
    rec.title = (name + " REMS: " + what + " " + (rec.date || "") + " (" + state + ")").replace(/\s+/g, " ").trim();
    out.push(rec);
  }
  return out.sort((x, y) => ((y.date || "") + y.key).localeCompare((x.date || "") + x.key));
}
__name(remsRecords, "remsRecords");
async function remsAll() {
  return memoized("rems", 36e5, async () => {
    try {
      return await snapshot("rems.json");
    } catch {
      return { records: await remsLive(), as_of: (/* @__PURE__ */ new Date()).toISOString().replace(/\.\d+Z$/, "Z"), from: "live" };
    }
  });
}
__name(remsAll, "remsAll");
async function remsLive() {
  return cached("rems-v1", 86400, async () => {
    const t = {};
    await Promise.all(Object.entries(REMS_FILES).map(async ([k, f]) => {
      const rows = parseCSV(await (await fetchOk(REMS_BASE + f + ".page", "FDA REMS@FDA (" + k + " file)", 3e4)).text());
      const miss = REMS_NEEDS[k].filter((c) => !(rows[0] && c in rows[0]));
      if (miss.length) throw new Error("FDA REMS " + k + " file is missing column(s) " + miss.join(", ") + " (blocked or format changed?)");
      t[k] = rows.filter((r) => r.REMSID);
    }));
    return remsRecords(t);
  });
}
__name(remsLive, "remsLive");
function remsSearch(all, a = {}, today = todayUTC()) {
  const sts = L(a.state).map(low), els = L(a.element).map(low), dateBy = a.date_by || "any";
  if (sts.some((s) => !REMS_STATES.includes(s))) throw new Error("state must be among " + REMS_STATES.join(", "));
  if (!REMS_DATE_BY.includes(dateBy)) throw new Error("date_by must be one of " + REMS_DATE_BY.join(", "));
  const okEls = Object.values(REMS_ELEMENTS);
  if (els.some((e) => !okEls.includes(e))) throw new Error("element must be among " + okEls.join(", "));
  const since = sinceFrom(a.since, a.recent_days, today), until = a.until || null;
  const field = { any: "date", approved: "approved_date", modified: "latest_version_date", released: "released_date" }[dateBy];
  const prod = L(a.product), app = L(a.application);
  let out = all.filter((r) => {
    const d = r[field];
    if ((since || until) && !d) return false;
    if (since && d < since) return false;
    if (until && d > until) return false;
    if (sts.length && !sts.includes(r.state)) return false;
    if (els.length && !els.every((e) => r.elements.includes(e))) return false;
    if (typeof a.shared_system === "boolean" && r.shared_system !== a.shared_system) return false;
    const names = [r.name, ...r.products.flatMap((p) => [p.trade_name || "", p.established_name || ""])];
    if (prod.length && !anyIn(names, prod)) return false;
    if (app.length && !anyIn(r.applications, app)) return false;
    if (a.keyword && !anyIn([...names, ...r.applications, r.goals || ""], [a.keyword])) return false;
    return true;
  });
  if (dateBy !== "any") out.sort((x, y) => ((y[field] || "") + y.key).localeCompare((x[field] || "") + x.key));
  out = dropExcluded(out, a.exclude, ["name", "goals"]);
  return out.slice(0, clampN(a.max_results, 500, 50));
}
__name(remsSearch, "remsSearch");
var HC = "https://www.canada.ca";
var SUR_OVERVIEW = HC + "/en/health-canada/services/drug-health-product-review-approval/submissions-under-review.html";
var SUR_PAGES = { "NDS|under_review": "new-drug-submissions-under-review", "SNDS|under_review": "supplemental-submissions-under-review", "NDS|completed": "new-drug-submissions-completed", "SNDS|completed": "supplemental-submissions-completed" };
var SUR_PAGE = /* @__PURE__ */ __name((s) => HC + "/en/health-canada/services/drug-health-product-review-approval/submissions-under-review/" + s + ".html", "SUR_PAGE");
var SUR_SOURCE = "Health Canada, Drug and Health Product Submissions Under Review (SUR) lists (canada.ca); contains information licensed under the Open Government Licence - Canada";
var SUR_CAVEAT = "Accepted into review is not an approval; Health Canada lists only some submission types and refreshes the lists about monthly. 'Cancelled by sponsor' and NON/NOD-withdrawal end a submission without a NOC.";
var SUR_CLASSES = [["access consortium", "access_consortium"], ["extraordinary use", "extraordinary_use"], ["new active substance", "new_active_substance"], ["biosimilar", "biosimilar"], ["priority review", "priority"], ["notice of compliance with conditions", "noc_c"], ["third-party data", "third_party_data"], ["aligned review", "hta_aligned"], ["covid-19", "covid19"], ["orbis type a", "orbis_a"], ["orbis type b", "orbis_b"], ["orbis type c", "orbis_c"]];
var STAGES = ["under_review", "completed"];
var SUBS = ["NDS", "SNDS"];
var OUTCOMES = ["approved", "cancelled", "negative", "other"];
function xlsxLink(html) {
  const links = [...new Set([...html.matchAll(/href="([^"]*submissions-under-review-(\d{4}-\d{2})\.xlsx)"/g)].map((m) => m[2] + " " + m[1]))].sort();
  if (!links.length) return null;
  const u = links[links.length - 1].split(" ")[1];
  return u.startsWith("http") ? u : HC + u;
}
__name(xlsxLink, "xlsxLink");
async function unzip(buf, wanted) {
  const b = new Uint8Array(buf), dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  let e = b.length - 22;
  while (e >= 0 && dv.getUint32(e, true) !== 101010256) e--;
  if (e < 0) throw new Error("not a zip file");
  let p = dv.getUint32(e + 16, true);
  const n = dv.getUint16(e + 10, true), out = {}, td = new TextDecoder();
  for (let k = 0; k < n; k++) {
    const method = dv.getUint16(p + 10, true), csize = dv.getUint32(p + 20, true), nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true), lo = dv.getUint32(p + 42, true);
    const name = td.decode(b.subarray(p + 46, p + 46 + nl));
    p += 46 + nl + xl + cl;
    if (!wanted(name)) continue;
    const start = lo + 30 + dv.getUint16(lo + 26, true) + dv.getUint16(lo + 28, true), data = b.subarray(start, start + csize);
    if (method === 0) out[name] = data;
    else if (method === 8) out[name] = new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());
  }
  return out;
}
__name(unzip, "unzip");
var xmlUnesc = /* @__PURE__ */ __name((s) => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(+d)).replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16))).replace(/&amp;/g, "&"), "xmlUnesc");
var tText = /* @__PURE__ */ __name((x) => [...x.matchAll(/<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g)].map((m) => xmlUnesc(m[1])).join(""), "tText");
var colIdx = /* @__PURE__ */ __name((ref) => {
  let n = 0;
  for (const ch of /^[A-Z]+/.exec(ref)[0]) n = n * 26 + ch.charCodeAt(0) - 64;
  return n - 1;
}, "colIdx");
async function readXlsx(buf) {
  const files = await unzip(buf, (n) => n.startsWith("xl/"));
  const td = new TextDecoder(), s = /* @__PURE__ */ __name((n) => files[n] ? td.decode(files[n]) : "", "s");
  const ss = [...s("xl/sharedStrings.xml").matchAll(/<si>([\s\S]*?)<\/si>/g)].map((m) => tText(m[1]));
  const rels = Object.fromEntries([...s("xl/_rels/workbook.xml.rels").matchAll(/<Relationship\b[^>]*>/g)].map((m) => [(/Id="([^"]+)"/.exec(m[0]) || [])[1], (/Target="([^"]+)"/.exec(m[0]) || [])[1]]));
  const out = {};
  for (const m of s("xl/workbook.xml").matchAll(/<sheet\b[^>]*>/g)) {
    const name = xmlUnesc((/name="([^"]*)"/.exec(m[0]) || [])[1] || ""), rid = (/r:id="([^"]+)"/.exec(m[0]) || [])[1];
    let target = String(rels[rid] || "").replace(/^\//, "");
    if (!target.startsWith("xl/")) target = "xl/" + target;
    const rows = [];
    for (const rm of s(target).matchAll(/<row\b[^>]*>([\s\S]*?)<\/row>/g)) {
      const row = [];
      for (const cm of rm[1].matchAll(/<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
        const attrs = cm[1], inner = cm[2] || "", ref = (/\br="([A-Z]+\d+)"/.exec(attrs) || [])[1], t = (/\bt="([^"]+)"/.exec(attrs) || [])[1];
        if (!ref) continue;
        const v = (/<v>([\s\S]*?)<\/v>/.exec(inner) || [])[1];
        const val = t === "s" && v != null ? ss[+v] : t === "inlineStr" ? tText(inner) : v != null ? xmlUnesc(v) : null;
        const i = colIdx(ref);
        while (row.length <= i) row.push(null);
        row[i] = val;
      }
      rows.push(row);
    }
    out[name] = rows;
  }
  return out;
}
__name(readXlsx, "readXlsx");
var clean = /* @__PURE__ */ __name((v) => typeof v === "string" ? v.replace(/\s+/g, " ").trim() : v, "clean");
function xlDate(v, month = false) {
  v = typeof v === "string" ? v.trim() : v;
  if (!v) return null;
  let d;
  const f = parseFloat(v);
  if (/^\d+(\.\d+)?$/.test(String(v)) && Number.isFinite(f)) d = new Date(Date.UTC(1899, 11, 30) + Math.floor(f) * DAY).toISOString().slice(0, 10);
  else {
    const m = /\d{4}-\d{2}(-\d{2})?/.exec(String(v));
    if (!m) return null;
    d = m[0];
  }
  return month ? d.slice(0, 7) : d;
}
__name(xlDate, "xlDate");
function surOutcome(text) {
  const t = low(text);
  if (!t) return null;
  if (t.includes("cancel")) return "cancelled";
  if (t.includes("non-compliance") || t.includes("deficiency") || t.includes("refus")) return "negative";
  if (t.includes("notice of compliance") && !t.includes("non") || t.startsWith("authorized")) return "approved";
  return "other";
}
__name(surOutcome, "surOutcome");
var slug = /* @__PURE__ */ __name((s) => low(s).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60), "slug");
function surRecords(sheets) {
  const out = [], seen = {};
  for (const [name, rows] of Object.entries(sheets)) {
    const ln = low(name), sub = ln.includes("supplement") ? "SNDS" : "NDS", stage = ln.includes("complete") ? "completed" : "under_review";
    let version = null;
    for (const r of rows.slice(0, 6)) for (const c of r) {
      const m = typeof c === "string" && /version:\s*(\d{4}-\d{2}-\d{2})/.exec(c);
      if (m && !version) version = m[1];
    }
    const hi = rows.slice(0, 15).findIndex((r) => r.some((c) => typeof c === "string" && c.includes("Medicinal Ingredient")));
    if (hi < 0) continue;
    const head = rows[hi].map((h) => low(clean(h) || ""));
    for (const r of rows.slice(hi + 1)) {
      const cell = [];
      head.forEach((h, i) => {
        if (h) cell.push([h, i < r.length ? r[i] : null]);
      });
      const g = /* @__PURE__ */ __name((...pre) => {
        const e = cell.find(([h]) => pre.some((p) => h.startsWith(p)));
        return e ? clean(e[1]) : null;
      }, "g");
      const ingr = g("medicinal ingredient");
      if (!ingr) continue;
      const classes = cell.filter(([h, v]) => h.startsWith("submission 'class'") && clean(v)).map(([h]) => (SUR_CLASSES.find(([fr]) => h.includes(fr)) || [, h])[1]);
      const control = g("submission control number");
      const accepted = xlDate(g("date accepted", "year, month accepted"), stage === "under_review");
      const ot = g("outcome of submission");
      const rec = {
        submission: sub,
        stage,
        control_number: control,
        ingredients: ingr,
        company: g("company name"),
        therapeutic_area: g("therapeutic area"),
        classes,
        new_active_substance: classes.includes("new_active_substance"),
        priority: classes.includes("priority"),
        noc_c: classes.includes("noc_c"),
        biosimilar: classes.includes("biosimilar"),
        accepted,
        outcome_text: ot,
        outcome: surOutcome(ot),
        concluded: xlDate(g("date submission concluded")),
        list_version: version,
        url: SUR_PAGE(SUR_PAGES[sub + "|" + stage]),
        source: SUR_SOURCE
      };
      let key;
      if (control) key = "hcsur:" + control;
      else {
        key = "hcsur:review:" + sub + ":" + slug(ingr) + ":" + slug(rec.company) + ":" + accepted;
        seen[key] = (seen[key] || 0) + 1;
        if (seen[key] > 1) key += ":" + seen[key];
      }
      rec.key = key;
      rec.date = rec.concluded || accepted;
      const tags = [sub, ...rec.new_active_substance ? ["NAS"] : [], ...rec.priority ? ["priority"] : []].join(" ");
      const what = stage === "under_review" ? "accepted into review " + accepted : ((ot || "concluded") + " " + (rec.concluded || "")).trim();
      rec.title = ingr + " (" + (rec.company || "company n/a") + ") Health Canada " + tags + ": " + what;
      out.push(rec);
    }
  }
  return out.sort((x, y) => ((y.date || "") + y.key).localeCompare((x.date || "") + x.key));
}
__name(surRecords, "surRecords");
async function surAll() {
  return memoized("hcsur", 36e5, async () => {
    try {
      return await snapshot("hc-sur.json");
    } catch {
      return { records: await surLive(), as_of: (/* @__PURE__ */ new Date()).toISOString().replace(/\.\d+Z$/, "Z"), from: "live" };
    }
  });
}
__name(surAll, "surAll");
function surExpand(r) {
  if (r.url && r.title) return r;
  const tags = [r.submission, ...r.new_active_substance ? ["NAS"] : [], ...r.priority ? ["priority"] : []].join(" ");
  const what = r.stage === "under_review" ? "accepted into review " + r.accepted : ((r.outcome_text || "concluded") + " " + (r.concluded || "")).trim();
  return {
    ...r,
    title: r.ingredients + " (" + (r.company || "company n/a") + ") Health Canada " + tags + ": " + what,
    url: SUR_PAGE(SUR_PAGES[r.submission + "|" + r.stage]),
    source: SUR_SOURCE
  };
}
__name(surExpand, "surExpand");
async function surLive() {
  return cached("hcsur-v1", 86400, async () => {
    const url = xlsxLink(await (await fetchOk(SUR_OVERVIEW, "Health Canada SUR overview page")).text());
    if (!url) throw new Error("no SUR Excel link found on " + SUR_OVERVIEW);
    const buf = await (await fetchOk(url, "Health Canada SUR workbook", 3e4)).arrayBuffer();
    const head = new Uint8Array(buf, 0, 2);
    if (head[0] !== 80 || head[1] !== 75) throw new Error("Health Canada SUR file is not an Excel workbook");
    return surRecords(await readXlsx(buf));
  });
}
__name(surLive, "surLive");
function surSearch(all, a = {}, today = todayUTC()) {
  const company = L(a.company), ingredient = L(a.ingredient), stages = L(a.stage).map(low), subs = L(a.submission).map((s) => s.toUpperCase()), outs = L(a.outcome).map(low);
  for (const [vals, ok, nm] of [[stages, STAGES, "stage"], [subs, SUBS, "submission"], [outs, OUTCOMES, "outcome"]]) if (vals.some((v) => !ok.includes(v))) throw new Error(nm + " must be among " + ok.join(", "));
  const since = sinceFrom(a.since, a.recent_days, today), until = a.until || null;
  let out = all.filter((n) => {
    if (company.length && !anyIn(n.company, company)) return false;
    if (ingredient.length && !anyIn(n.ingredients, ingredient)) return false;
    if (a.keyword && !anyIn([n.ingredients, n.company, n.therapeutic_area, n.outcome_text].map((x) => x || "").join(" "), [a.keyword])) return false;
    if (stages.length && !stages.includes(n.stage)) return false;
    if (subs.length && !subs.includes(n.submission)) return false;
    if (outs.length && !outs.includes(n.outcome)) return false;
    if (a.new_active_substance === true && !n.new_active_substance) return false;
    if (a.priority === true && !n.priority) return false;
    const d = n.date || "";
    if (since && !(d && d >= since.slice(0, d.length))) return false;
    if (until && !(d && d <= until.slice(0, d.length))) return false;
    return true;
  });
  out = dropExcluded(out, a.exclude, ["ingredients", "company", "therapeutic_area"]);
  return out.slice(0, clampN(a.max_results, 500, 50));
}
__name(surSearch, "surSearch");
var RC_SOURCE = "U.S. Food and Drug Administration, openFDA drug enforcement reports (open.fda.gov); public domain";
var RC_CAVEAT = "A recall is a firm's removal or correction of product, classified by FDA; it is not a finding about every lot or about the drug's safety in general. openFDA results are unvalidated; check FDA before relying on them.";
var RC_CLASSES = ["Class I", "Class II", "Class III", "Not Yet Classified"];
var RC_STATUSES = ["Ongoing", "Completed", "Terminated"];
var RC_DATE_BY = { report: "report_date", initiated: "recall_initiation_date", classified: "center_classification_date" };
var ymd = /* @__PURE__ */ __name((d) => {
  const m = /^(\d{4})(\d{2})(\d{2})$/.exec(String(d || "").trim());
  return m ? m[1] + "-" + m[2] + "-" + m[3] : null;
}, "ymd");
var short = /* @__PURE__ */ __name((s, n = 300) => {
  s = String(s || "").replace(/\s+/g, " ").trim();
  if (s.length <= n) return s || null;
  const c = s.slice(0, n);
  return c.slice(0, c.lastIndexOf(" ") > 0 ? c.lastIndexOf(" ") : n) + " ...";
}, "short");
function rcClass(c) {
  c = String(c || "").trim();
  const k = RC_CLASSES.find((x) => low(x) === low(c));
  if (k) return k;
  const m = /^(?:class\s*)?(i{1,3}|[123])$/i.exec(c);
  if (m) return "Class " + ({ 1: "I", 2: "II", 3: "III" }[m[1]] || m[1].toUpperCase());
  throw new Error("classification must be among " + RC_CLASSES.join(", ") + " (or 1 / 2 / 3)");
}
__name(rcClass, "rcClass");
function rcApp(a) {
  const m = /^\s*(?:NDA|ANDA|BLA|BL)?\s*0*(\d{4,6})\s*$/i.exec(a || "");
  if (!m) throw new Error("application must look like 'NDA 021402', 'ANDA 202882', 'BLA 761308' or '021402'");
  return m[1].padStart(6, "0");
}
__name(rcApp, "rcApp");
var enc = /* @__PURE__ */ __name((v) => encodeURIComponent(String(v).replace(/["\\]/g, "")).replace(/%20/g, "+"), "enc");
var d8 = /* @__PURE__ */ __name((d) => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) throw new Error("dates must be YYYY-MM-DD");
  return d.replace(/-/g, "");
}, "d8");
function rcSearchQuery(a, since, until) {
  const by = a.date_by || "report";
  if (!RC_DATE_BY[by]) throw new Error("date_by must be one of " + Object.keys(RC_DATE_BY).join(", "));
  const parts = [RC_DATE_BY[by] + ":[" + (since ? d8(since) : "19000101") + "+TO+" + (until ? d8(until) : "20991231") + "]"];
  const q = /* @__PURE__ */ __name((v) => '"' + enc(v) + '"', "q");
  const firm = L(a.firm), drug = L(a.drug), app = L(a.application), cls = L(a.classification), st = L(a.status);
  if (firm.length) parts.push("(" + firm.map((f) => "recalling_firm:" + q(f) + "+openfda.manufacturer_name:" + q(f)).join("+") + ")");
  if (drug.length) parts.push("(" + drug.map((d) => "openfda.brand_name:" + q(d) + "+openfda.generic_name:" + q(d) + "+openfda.substance_name:" + q(d) + "+product_description:" + q(d)).join("+") + ")");
  if (app.length) parts.push("(" + app.map((x) => "openfda.application_number:*" + rcApp(x)).join("+") + ")");
  if (cls.length) parts.push("(" + cls.map((c) => "classification:" + q(rcClass(c))).join("+") + ")");
  if (st.length) {
    const ss = st.map((s) => s.charAt(0).toUpperCase() + s.slice(1).toLowerCase());
    if (ss.some((s) => !RC_STATUSES.includes(s))) throw new Error("status must be among " + RC_STATUSES.join(", "));
    parts.push("(" + ss.map((s) => "status:" + q(s)).join("+") + ")");
  }
  if (a.rx_only === true) parts.push('openfda.product_type:"HUMAN+PRESCRIPTION+DRUG"');
  return parts.join("+AND+");
}
__name(rcSearchQuery, "rcSearchQuery");
function rcNormalize(r) {
  const o = r.openfda || {}, num = r.recall_number, desc = r.product_description || "";
  const drug = (o.brand_name || [])[0] || (o.generic_name || [])[0] || null;
  const rec = {
    key: "recall:" + (num || r.event_id + ":" + slug(desc).slice(0, 40)),
    recall_number: num || null,
    event_id: r.event_id || null,
    classification: r.classification || null,
    status: r.status || null,
    recalling_firm: r.recalling_firm || null,
    brand_names: o.brand_name || [],
    generic_names: o.generic_name || [],
    applications: o.application_number || [],
    product_type: (o.product_type || [null])[0],
    route: o.route || [],
    product: short(desc),
    reason: short(r.reason_for_recall, 400),
    voluntary_mandated: r.voluntary_mandated || null,
    distribution: short(r.distribution_pattern, 160),
    quantity: short(r.product_quantity, 120),
    country: r.country || null,
    initiated_date: ymd(r.recall_initiation_date),
    classified_date: ymd(r.center_classification_date),
    report_date: ymd(r.report_date),
    termination_date: ymd(r.termination_date),
    url: num ? "https://api.fda.gov/drug/enforcement.json?search=recall_number:%22" + num + "%22" : "https://api.fda.gov/drug/enforcement.json?search=event_id:%22" + r.event_id + "%22",
    source: RC_SOURCE
  };
  rec.date = rec.report_date;
  const name = drug || (desc ? desc.split(",")[0].slice(0, 60) : "product");
  rec.title = [(rec.classification || "Unclassified") + " recall", rec.report_date, rec.recalling_firm, "(" + name + ")"].filter(Boolean).join(" ");
  return rec;
}
__name(rcNormalize, "rcNormalize");
async function rcSearch(a, getJSON2, today = todayUTC()) {
  const since = sinceFrom(a.since, a.recent_days, today), until = a.until || null, max = clampN(a.max_results, 500, 50);
  const local = !!(a.keyword || L(a.exclude).length), limit = Math.min(local ? Math.max(max, 300) : max, 1e3);
  const sortF = RC_DATE_BY[a.date_by || "report"] || "report_date";
  const rows = [];
  for (let skip = 0; skip < limit; skip += 100) {
    const n = Math.min(100, limit - skip);
    const d = await getJSON2("https://api.fda.gov/drug/enforcement.json?search=" + rcSearchQuery(a, since, until) + "&sort=" + sortF + ":desc&limit=" + n + "&skip=" + skip);
    const res = d?.results || [];
    rows.push(...res);
    if (res.length < n) break;
  }
  let out = rows.map(rcNormalize);
  if (a.keyword) out = out.filter((n) => anyIn([n.product, n.reason, n.recalling_firm, ...n.brand_names, ...n.generic_names].join(" "), [a.keyword]));
  out = dropExcluded(out, a.exclude, ["title", "product", "reason"]);
  return out.slice(0, max);
}
__name(rcSearch, "rcSearch");
var S = { type: "string" };
var SA = /* @__PURE__ */ __name((d) => ({ type: "array", items: { type: "string" }, description: d }), "SA");
var DATES = {
  since: { type: "string", description: "Earliest date, YYYY-MM-DD." },
  until: { type: "string", description: "Latest date, YYYY-MM-DD." },
  recent_days: { type: "integer", minimum: 0, maximum: 16e3, description: "Only the last N days (combines with since)." }
};
function makeRegulatoryTools(getJSON2) {
  return {
    rems_programs: {
      description: "Find FDA REMS safety programs by product or application number, newest event first, including current elements and whether FDA released the program. A REMS is a safety program, not an approval. Every record includes source_url, verified_as_of, and verify_hash. Read-only. Not medical or investment advice.",
      inputSchema: { type: "object", properties: {
        product: SA("Product, trade or established name(s), substring match, e.g. 'isotretinoin'."),
        application: SA("Application number(s), e.g. 'NDA 021402' or '021402'."),
        keyword: { ...S, description: "Free text over names, application numbers and goals." },
        state: { type: "array", items: { type: "string", enum: REMS_STATES }, description: "Keep only these states." },
        element: { type: "array", items: { type: "string", enum: Object.values(REMS_ELEMENTS) }, description: "Require all of these current elements." },
        shared_system: { type: "boolean", description: "true = shared-system REMS only; false = single-sponsor only." },
        ...DATES,
        date_by: { type: "string", enum: REMS_DATE_BY, default: "any", description: "Which date the window and sort use: any (latest event), approved, modified, released." },
        exclude: SA("Drop records whose name or goals contain any of these."),
        max_results: { type: "integer", default: 50, maximum: 500, description: "Maximum records (1-500)." }
      } },
      async run(a) {
        const d = await remsAll();
        return { results: remsSearch(d.records, a).map((r) => r.source ? r : { ...r, source: REMS_SOURCE }), data_as_of: d.as_of, caveat: REMS_CAVEAT };
      }
    },
    health_canada_submissions: {
      description: "Track Health Canada submissions accepted into review and how completed ones ended, newest first. Accepted into review is not an approval; the lists refresh about monthly. Every record includes source_url, verified_as_of, and verify_hash. Read-only. Not medical or investment advice.",
      inputSchema: { type: "object", properties: {
        company: SA("Company name(s), substring match."),
        ingredient: SA("Medicinal ingredient(s), substring match."),
        keyword: { ...S, description: "Free text over ingredient, company, therapeutic area and outcome." },
        stage: { type: "array", items: { type: "string", enum: STAGES }, description: "under_review and/or completed." },
        submission: { type: "array", items: { type: "string", enum: SUBS }, description: "NDS and/or SNDS." },
        outcome: { type: "array", items: { type: "string", enum: OUTCOMES }, description: "Completed rows only: approved, cancelled, negative, other." },
        new_active_substance: { type: "boolean", default: false, description: "New active substances only." },
        priority: { type: "boolean", default: false, description: "Priority reviews only." },
        ...DATES,
        exclude: SA("Drop rows whose ingredient, company or therapeutic area contain any of these."),
        max_results: { type: "integer", default: 50, maximum: 500, description: "Maximum records (1-500)." }
      } },
      async run(a) {
        const d = await surAll();
        return { results: surSearch(d.records, a).map(surExpand), data_as_of: d.as_of, caveat: SUR_CAVEAT };
      }
    },
    fda_drug_recalls: {
      description: "Find FDA drug recalls by firm, drug, application, class, or status, newest first. A recall is a product removal or correction, not a finding about the drug in general. Every record includes source_url, verified_as_of, and verify_hash. Read-only. Not medical or investment advice.",
      inputSchema: { type: "object", properties: {
        firm: SA("Recalling firm or manufacturer name(s)."),
        drug: SA("Brand, generic or substance name(s), also matched in the product description."),
        application: SA("Application number(s), e.g. 'ANDA 202882' or '021402'."),
        classification: SA("Class I, Class II, Class III or Not Yet Classified (or 1 / 2 / 3)."),
        status: SA("Ongoing, Completed or Terminated."),
        keyword: { ...S, description: "Free text over product, reason and firm (filtered over up to 300 recent matches)." },
        rx_only: { type: "boolean", default: false, description: "Human prescription drugs only." },
        ...DATES,
        date_by: { type: "string", enum: Object.keys(RC_DATE_BY), default: "report", description: "Which date the window and sort use: report, initiated, classified." },
        exclude: SA("Drop records whose title, product or reason contain any of these."),
        max_results: { type: "integer", default: 50, maximum: 500, description: "Maximum records (1-500)." }
      } },
      async run(a) {
        return { results: await rcSearch(a, getJSON2), caveat: RC_CAVEAT };
      }
    }
  };
}
__name(makeRegulatoryTools, "makeRegulatoryTools");


export { makeRegulatoryTools };
