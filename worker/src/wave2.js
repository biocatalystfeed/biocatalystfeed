// Wave 2 hosted read-only tools: canonical drug-program lookup and programs by target.
// Sources: Open Targets Platform GraphQL (CC0), RxNorm, NCI Thesaurus, ClinicalTrials.gov.
// Never calls the ChEMBL API. Open Targets drug IDs may look like CHEMBL accessions; that is the Platform key.
const UA = "BioCatalystFeed-hosted (+https://github.com/biocatalystfeed/biocatalystfeed; contact@biocat.ai)";
const OT_GQL = "https://api.platform.opentargets.org/api/v4/graphql";
const OT_DRUG = "https://platform.opentargets.org/drug/";
const OT_TARGET = "https://platform.opentargets.org/target/";
const RXNAV = "https://rxnav.nlm.nih.gov/REST";
const NCI = "https://api-evsrest.nci.nih.gov/api/v1";
const PROV = "Every record includes source_url, verified_as_of, and verify_hash. Read-only. Not medical or investment advice.";
const DISCLAIMER = "Annotation and registry data only. Not medical, legal, or investment advice. No efficacy, comparative, or approval-likelihood claims.";
const ACTIVE = "NOT_YET_RECRUITING,RECRUITING,ENROLLING_BY_INVITATION,ACTIVE_NOT_RECRUITING";
const GENERIC = new Set(["glp-1 ra", "glp-1 ras", "glp-1ra", "glp1 ra", "glp1ra", "drug", "tablet", "injection"]);
const STAGE_RANK = { APPROVAL: 80, PHASE_4: 70, PHASE4: 70, PHASE_3: 60, PHASE3: 60, PHASE_2_3: 50, PHASE_2: 40, PHASE2: 40, PHASE_1_2: 30, PHASE_1: 20, PHASE1: 20, EARLY_PHASE_1: 10, EARLY_PHASE1: 10, IND: 5, PRECLINICAL: 1, UNKNOWN: 0, WITHDRAWAL: 0 };
const clamp = (n, hi, d, lo = 1) => Math.max(lo, Math.min(Number.isFinite(+n) ? Math.floor(+n) : d, hi));
const norm = s => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
const uniq = (items, limit) => { const out = [], seen = new Set(); for (const x of items || []) { const s = String(x || "").trim(); if (!s) continue; const k = s.toLowerCase(); if (seen.has(k)) continue; seen.add(k); out.push(s); if (limit && out.length >= limit) break; } return out; };

const DRUG_QUERY = `query DrugProgram($id: String!) { drug(chemblId: $id) { id name drugType maximumClinicalStage synonyms { label } tradeNames { label } mechanismsOfAction { rows { mechanismOfAction actionType targetName targets { id approvedSymbol approvedName } } } indications { count rows { maxClinicalStage disease { id name } } } } }`;
const SEARCH_QUERY = `query SearchEntities($q: String!, $entities: [String!]) { search(queryString: $q, entityNames: $entities, page: {index: 0, size: 8}) { hits { id name entity score } } }`;
const TARGET_QUERY = `query TargetPrograms($id: String!) { target(ensemblId: $id) { id approvedSymbol approvedName drugAndClinicalCandidates { count rows { maxClinicalStage drug { id name drugType maximumClinicalStage mechanismsOfAction { rows { mechanismOfAction actionType targetName } } } diseases { disease { id name } } } } } }`;

function cleanQuery(q, what = "query") {
  const s = String(q || "").trim().replace(/\s+/g, " ");
  if (s.length < 2) throw new Error(`${what} must be at least 2 characters`);
  if (s.length > 80) throw new Error(`${what} must be 80 characters or fewer`);
  return s;
}
function stageRank(stage) {
  if (!stage) return 0;
  const key = String(stage).trim().toUpperCase().replace(/[\s-]+/g, "_");
  if (key in STAGE_RANK) return STAGE_RANK[key];
  const m = /([1-4])/.exec(key);
  return m ? Number(m[1]) * 20 : 0;
}
function parseMinPhase(minPhase) {
  if (minPhase == null || minPhase === "") return 0;
  if (/^\d+$/.test(String(minPhase).trim())) {
    const n = Number(minPhase);
    if (n <= 0) return 0;
    if (n > 4) return STAGE_RANK.APPROVAL;
    return n === 4 ? STAGE_RANK.PHASE_4 : n * 20;
  }
  const key = String(minPhase).trim().toUpperCase().replace(/[\s-]+/g, "_");
  const aliases = { APPROVED: "APPROVAL", APPROVAL: "APPROVAL", PHASE4: "PHASE_4", PHASE_4: "PHASE_4", PHASE3: "PHASE_3", PHASE_3: "PHASE_3", PHASE2: "PHASE_2", PHASE_2: "PHASE_2", PHASE1: "PHASE_1", PHASE_1: "PHASE_1", EARLY_PHASE1: "EARLY_PHASE_1", EARLY_PHASE_1: "EARLY_PHASE_1" };
  const mapped = aliases[key] || key;
  if (!(mapped in STAGE_RANK)) throw new Error("min_phase must be a clinical stage such as PHASE2, PHASE3, PHASE4, or APPROVAL");
  return STAGE_RANK[mapped];
}
function labels(rows) {
  return uniq((rows || []).map(r => (r && r.label) || r).filter(lab => lab && String(lab).trim().length >= 3 && !GENERIC.has(String(lab).trim().toLowerCase())), 30);
}
const PROV_FIELDS = new Set(["verified_as_of", "verify_hash", "source_url", "retrieved"]);
function canon(v) {
  if (v === null || typeof v !== "object") return JSON.stringify(v);
  if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
  return "{" + Object.keys(v).sort().map(k => JSON.stringify(k) + ":" + canon(v[k])).join(",") + "}";
}
async function sha(s) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return "sha256:" + [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
}
async function stamp(r, asOf) {
  if (!r || typeof r !== "object") return r;
  const body = {};
  for (const [k, v] of Object.entries(r)) if (!PROV_FIELDS.has(k) && !k.startsWith("ticker_")) body[k] = v;
  r.verified_as_of = asOf; r.source_url = r.source_url || r.url || null; r.verify_hash = await sha(canon(body));
  return r;
}

async function fetchJson(url, { method = "GET", body, timeout = 15000, what } = {}) {
  let r;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      r = await fetch(url, { method, headers: { "user-agent": UA, accept: "application/json", ...(body ? { "content-type": "application/json" } : {}) }, body, signal: AbortSignal.timeout(timeout) });
    } catch (e) {
      throw new Error(`${what || new URL(url).host} unavailable (${e.name === "TimeoutError" ? "timed out" : "network error"}); try again later`);
    }
    if (r.ok) return r.json();
    if (![429, 500, 502, 503, 504].includes(r.status) || attempt) break;
    await new Promise(s => setTimeout(s, 1200));
  }
  if (r.status === 429) throw new Error(`${what || new URL(url).host} rate-limited the request; try again later`);
  throw new Error(`${what || new URL(url).host} HTTP ${r.status}`);
}

async function graphql(query, variables) {
  const d = await fetchJson(OT_GQL, { method: "POST", body: JSON.stringify({ query, variables: variables || {} }), timeout: 18000, what: "Open Targets" });
  if (d?.errors && !d?.data) throw new Error("Open Targets GraphQL error: " + d.errors.map(e => e.message || e).slice(0, 3).join("; "));
  return d?.data || {};
}

async function rxnormResolve(query) {
  const out = { rxcui: null, ingredient: null, names: [] };
  let rxcui = /^\d{2,8}$/.test(query) ? query : null;
  if (!rxcui) {
    const d = await fetchJson(`${RXNAV}/rxcui.json?name=${encodeURIComponent(query)}`, { what: "RxNorm" });
    rxcui = d?.idGroup?.rxnormId?.[0] || null;
    if (!rxcui) {
      const approx = await fetchJson(`${RXNAV}/approximateTerm.json?term=${encodeURIComponent(query)}&maxEntries=5`, { what: "RxNorm" });
      for (const c of approx?.approximateGroup?.candidate || []) {
        if (c?.name && norm(c.name) === norm(query) && c.rxcui) { rxcui = String(c.rxcui); break; }
      }
    }
  }
  if (!rxcui) return out;
  const props = await fetchJson(`${RXNAV}/rxcui/${encodeURIComponent(rxcui)}/properties.json`, { what: "RxNorm" });
  const pname = props?.properties?.name, tty = props?.properties?.tty;
  const related = await fetchJson(`${RXNAV}/rxcui/${encodeURIComponent(rxcui)}/related.json?tty=IN+BN`, { what: "RxNorm" });
  let ingredient = null, ingredientRxcui = null; const brands = [];
  for (const g of related?.relatedGroup?.conceptGroup || []) {
    for (const p of g.conceptProperties || []) {
      if (g.tty === "IN" && p.name) { ingredient = p.name; ingredientRxcui = String(p.rxcui || ""); }
      if (g.tty === "BN" && p.name) brands.push(p.name);
    }
  }
  if (tty === "IN" && pname) { ingredient = pname; ingredientRxcui = rxcui; }
  return { rxcui: ingredientRxcui || rxcui, ingredient: ingredient || (tty === "IN" ? pname : null), names: uniq([pname, ingredient, ...brands], 20), tty };
}

async function nciResolve(query) {
  const d = await fetchJson(`${NCI}/concept/ncit/search?term=${encodeURIComponent(query)}&pageSize=5`, { what: "NCI Thesaurus" });
  const concepts = d?.concepts || [];
  const qn = norm(query);
  let hit = concepts.find(c => norm(c.name) === qn) || concepts[0] || null;
  if (!hit?.code) return { code: null, name: null, synonyms: [] };
  const detail = await fetchJson(`${NCI}/concept/ncit/${encodeURIComponent(hit.code)}?include=summary`, { what: "NCI Thesaurus" });
  const synonyms = uniq((detail?.synonyms || []).map(s => s.name), 25);
  const names = uniq([detail?.name || hit.name, ...synonyms], 30);
  if (!names.some(n => { const nn = norm(n); return nn === qn || nn.includes(qn) || qn.includes(nn); })) return { code: null, name: null, synonyms: [] };
  return { code: hit.code, name: detail?.name || hit.name, synonyms };
}

async function otSearch(query, entity) {
  const data = await graphql(SEARCH_QUERY, { q: query, entities: [entity] });
  return data?.search?.hits || [];
}
function pickHit(hits, ...needles) {
  if (!hits.length) return null;
  const norms = needles.filter(Boolean).map(norm);
  for (const h of hits) if (h.name && norms.includes(norm(h.name))) return h;
  for (const h of hits) { const hn = norm(h.name); if (hn && norms.some(n => n && (n === hn || hn.includes(n) || n.includes(hn)))) return h; }
  return hits[0];
}
function moaRows(drug) {
  return (drug?.mechanismsOfAction?.rows || []).map(r => ({
    mechanism: r.mechanismOfAction, action_type: r.actionType, target_name: r.targetName,
    targets: (r.targets || []).map(t => ({ ensembl_id: t.id, symbol: t.approvedSymbol, name: t.approvedName })),
  }));
}
function leadIndications(drug, limit) {
  const rows = (drug?.indications?.rows || []).filter(r => r?.disease?.name).map(r => ({ name: r.disease.name, id: r.disease.id, max_clinical_stage: r.maxClinicalStage }));
  rows.sort((a, b) => stageRank(b.max_clinical_stage) - stageRank(a.max_clinical_stage) || String(a.name).localeCompare(b.name));
  const out = [], seen = new Set();
  for (const r of rows) { const k = r.name.toLowerCase(); if (seen.has(k)) continue; seen.add(k); out.push(r); if (out.length >= limit) break; }
  return out;
}
function programDiseases(row, limit = 8) {
  const out = [], seen = new Set();
  for (const d of row.diseases || []) {
    const name = d?.disease?.name; if (!name || seen.has(name.toLowerCase())) continue;
    seen.add(name.toLowerCase()); out.push({ name, id: d.disease.id });
    if (out.length >= limit) break;
  }
  return out;
}

async function ctgovTrials(intervention, maxTrials) {
  const q = new URLSearchParams({ format: "json", pageSize: String(maxTrials), countTotal: "true", "query.intr": intervention, "filter.overallStatus": ACTIVE, sort: "LastUpdatePostDate:desc",
    fields: "NCTId,BriefTitle,OverallStatus,Phase,LeadSponsorName,Condition,InterventionName,StartDate,PrimaryCompletionDate" });
  const url = `https://clinicaltrials.gov/api/v2/studies?${q}`;
  const d = await fetchJson(url, { what: "ClinicalTrials.gov" });
  const trials = [], sponsors = [];
  for (const s of d?.studies || []) {
    const p = s.protocolSection || {}, ident = p.identificationModule || {}, st = p.statusModule || {}, design = p.designModule || {};
    const spons = p.sponsorCollaboratorsModule?.leadSponsor?.name, nct = ident.nctId;
    if (!nct) continue;
    if (spons) sponsors.push(spons);
    trials.push({ nct_id: nct, title: ident.briefTitle, status: st.overallStatus, phases: design.phases || [], sponsor: spons || null,
      conditions: p.conditionsModule?.conditions || [], url: `https://clinicaltrials.gov/study/${nct}`, source_url: `https://clinicaltrials.gov/api/v2/studies/${nct}` });
  }
  return { trials, active_trial_count: d?.totalCount ?? trials.length, sponsors: uniq(sponsors, 12), nct_ids: trials.map(t => t.nct_id) };
}

async function drugProgramLookup(a) {
  const q = cleanQuery(a.query);
  const maxTrials = clamp(a.max_trials, 15, 8);
  const maxIndications = clamp(a.max_indications, 12, 8);
  const resolved = [];
  let rx = { rxcui: null, ingredient: null, names: [] }, nci = { code: null, name: null, synonyms: [] };
  let otId = /^CHEMBL\d+$/i.test(q) ? q.toUpperCase() : null;
  if (!otId) {
    try { rx = await rxnormResolve(q); if (rx.ingredient || rx.rxcui) resolved.push("rxnorm"); } catch { rx = { rxcui: null, ingredient: null, names: [] }; }
    try { nci = await nciResolve(q); if (nci.code) resolved.push("nci_thesaurus"); } catch { nci = { code: null, name: null, synonyms: [] }; }
    const terms = uniq([rx.ingredient, nci.name, q, ...(rx.names || [])], 4);
    for (const term of terms) {
      const hit = pickHit(await otSearch(term, "drug"), term, rx.ingredient, nci.name, q);
      if (hit) { otId = hit.id; resolved.push("open_targets_search"); break; }
    }
    if (!otId) throw new Error(`no Open Targets drug program matched ${JSON.stringify(q)}`);
  }
  const drug = (await graphql(DRUG_QUERY, { id: otId }))?.drug;
  if (!drug) throw new Error(`Open Targets has no drug record for ${otId}`);
  resolved.push("open_targets_drug");
  const synonyms = uniq([...labels(drug.synonyms), ...(rx.names || []), ...(nci.synonyms || [])], 30);
  const trade = labels(drug.tradeNames);
  const intervention = rx.ingredient || drug.name || q;
  let trials = { trials: [], active_trial_count: 0, sponsors: [], nct_ids: [] }, trialsError = null;
  try { trials = await ctgovTrials(intervention, maxTrials); resolved.push("clinicaltrials_gov"); }
  catch (e) { trialsError = String(e.message || e); }
  const targets = [], seen = new Set();
  for (const row of moaRows(drug)) for (const t of row.targets) {
    const k = t.ensembl_id || t.symbol; if (!k || seen.has(k)) continue; seen.add(k); targets.push(t);
  }
  const rec = {
    key: `drug:${drug.id}`, query: q, canonical_name: drug.name || q, synonyms, trade_names: trade,
    modality: drug.drugType, drug_type: drug.drugType, max_clinical_stage: drug.maximumClinicalStage,
    targets, mechanisms_of_action: moaRows(drug), lead_indications: leadIndications(drug, maxIndications),
    indication_count: drug.indications?.count ?? null, sponsors: trials.sponsors, active_trial_count: trials.active_trial_count,
    trials: trials.trials,
    identifiers: { open_targets_id: drug.id, rxcui: rx.rxcui, nci_thesaurus_code: nci.code, nct_ids: trials.nct_ids },
    resolved_via: uniq(resolved), url: OT_DRUG + drug.id, source_url: OT_DRUG + drug.id,
    sources: ["Open Targets Platform GraphQL (CC0 1.0)", "RxNorm / RxNav (NLM, public domain)", "NCI Thesaurus EVS REST (public domain)", "ClinicalTrials.gov API v2 (NLM, public domain)"],
    disclaimer: DISCLAIMER,
  };
  if (trialsError) rec.trials_error = trialsError;
  const asOf = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  for (const t of rec.trials) await stamp(t, asOf);
  return stamp(rec, asOf);
}

async function programsByTarget(a) {
  const q = cleanQuery(a.target, "target");
  const limit = clamp(a.limit, 12, 8);
  const maxTrials = clamp(a.max_trials, 3, 2, 0);
  const minRank = parseMinPhase(a.min_phase);
  const modality = String(a.modality || "").trim().toLowerCase() || null;
  let ensembl = /^ENSG\d{11}$/i.test(q) ? q.toUpperCase() : null;
  if (!ensembl) {
    const hit = pickHit(await otSearch(q, "target"), q);
    if (!hit) throw new Error(`no Open Targets target matched ${JSON.stringify(q)}`);
    ensembl = hit.id;
  }
  const tgt = (await graphql(TARGET_QUERY, { id: ensembl }))?.target;
  if (!tgt) throw new Error(`Open Targets has no target record for ${ensembl}`);
  let rows = [];
  for (const row of tgt.drugAndClinicalCandidates?.rows || []) {
    const drug = row.drug || {}; if (!drug.id) continue;
    const stage = row.maxClinicalStage || drug.maximumClinicalStage;
    if (stageRank(stage) < minRank) continue;
    const dtype = drug.drugType || "";
    if (modality && !dtype.toLowerCase().includes(modality)) continue;
    rows.push({
      key: `program:${tgt.id}:${drug.id}`, canonical_name: drug.name, open_targets_id: drug.id,
      modality: dtype || null, drug_type: dtype || null, max_clinical_stage: stage, drug_max_clinical_stage: drug.maximumClinicalStage,
      mechanisms_of_action: (drug.mechanismsOfAction?.rows || []).map(m => ({ mechanism: m.mechanismOfAction, action_type: m.actionType, target_name: m.targetName })),
      indications: programDiseases(row), target_symbol: tgt.approvedSymbol, ensembl_id: tgt.id,
      url: OT_DRUG + drug.id, source_url: OT_DRUG + drug.id, sponsors: [],
      trial_summary: { active_trial_count: null, key_ncts: [], trials: [] }, disclaimer: DISCLAIMER,
    });
  }
  rows.sort((x, y) => stageRank(y.max_clinical_stage) - stageRank(x.max_clinical_stage) || String(x.canonical_name || "").localeCompare(y.canonical_name || ""));
  rows = rows.slice(0, limit);
  if (maxTrials) {
    await Promise.all(rows.map(async rec => {
      if (!rec.canonical_name) return;
      try {
        const info = await ctgovTrials(rec.canonical_name, maxTrials);
        rec.sponsors = info.sponsors;
        rec.trial_summary = { active_trial_count: info.active_trial_count, key_ncts: info.nct_ids, trials: info.trials };
      } catch (e) { rec.trials_error = String(e.message || e); }
    }));
  }
  const asOf = new Date().toISOString().replace(/\.\d+Z$/, "Z");
  for (const rec of rows) {
    for (const t of rec.trial_summary?.trials || []) await stamp(t, asOf);
    await stamp(rec, asOf);
  }
  return stamp({
    key: `target:${tgt.id}`, query: q, ensembl_id: tgt.id, target_symbol: tgt.approvedSymbol, target_name: tgt.approvedName,
    candidate_count: tgt.drugAndClinicalCandidates?.count ?? null, returned: rows.length,
    filters: { min_phase: a.min_phase ?? null, modality: a.modality ?? null, limit },
    programs: rows, url: OT_TARGET + tgt.id, source_url: OT_TARGET + tgt.id,
    sources: ["Open Targets Platform GraphQL (CC0 1.0)", "ClinicalTrials.gov API v2 (NLM, public domain)"],
    disclaimer: DISCLAIMER,
  }, asOf);
}

export function makeWave2Tools() {
  return {
    drug_program_lookup: {
      description: `Find a canonical drug or clinical-program record from a name, brand, development code, synonym, RxCUI, or Open Targets ID. Returns canonical name, synonyms, modality, targets and mechanisms of action, lead indications and highest clinical stage, sponsors, active or upcoming ClinicalTrials.gov trials, and identifiers (Open Targets ID, RxCUI, NCI Thesaurus code, NCT IDs). Sources: Open Targets Platform (CC0), RxNorm, NCI Thesaurus, ClinicalTrials.gov. ${PROV}`,
      inputSchema: { type: "object", properties: {
        query: { type: "string", description: "Drug name, brand, development code, synonym, RxCUI, or Open Targets ID (e.g. 'semaglutide', 'Ozempic', 'lecanemab')." },
        max_trials: { type: "integer", default: 8, maximum: 15, description: "Maximum active or upcoming ClinicalTrials.gov trials to attach (1-15)." },
        max_indications: { type: "integer", default: 8, maximum: 12, description: "Maximum lead indications to return, highest clinical stage first." } }, required: ["query"] },
      run: drugProgramLookup,
    },
    programs_by_target: {
      description: `Find known drug programs for a gene symbol, target name, or Ensembl ID. Each program has canonical drug name, modality, mechanism of action, indications, max clinical stage, sponsors, and a short ClinicalTrials.gov trial summary with key NCT IDs. Optional filters: min_phase, modality, limit. Sources: Open Targets Platform (CC0) and ClinicalTrials.gov. ${PROV}`,
      inputSchema: { type: "object", properties: {
        target: { type: "string", description: "Gene symbol, target name, or Ensembl gene ID (e.g. 'GLP1R', 'PCSK9', 'PDCD1', 'KRAS')." },
        min_phase: { type: "string", description: "Keep programs at or above this clinical stage: PHASE1, PHASE2, PHASE3, PHASE4, or APPROVAL." },
        modality: { type: "string", description: "Keep programs whose Open Targets drug type contains this text (e.g. 'Antibody', 'Small molecule')." },
        limit: { type: "integer", default: 8, maximum: 12, description: "Maximum programs to return (1-12)." },
        max_trials: { type: "integer", default: 2, maximum: 3, description: "Maximum active ClinicalTrials.gov trials to attach per program (0-3)." } }, required: ["target"] },
      run: programsByTarget,
    },
  };
}
