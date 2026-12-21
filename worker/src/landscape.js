const __name = (target, value) => target;
var ACTIVE = "NOT_YET_RECRUITING,RECRUITING,ENROLLING_BY_INVITATION,ACTIVE_NOT_RECRUITING";
var STOPPED = "SUSPENDED,TERMINATED,WITHDRAWN";
var PH = ["EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA"];
var CT = "https://clinicaltrials.gov/api/v2/studies";
var SRC = { source: "ClinicalTrials.gov API v2 (NLM; public data)", method: "aggregated from official registry records (sponsor-reported)" };
var rank = /* @__PURE__ */ __name((p) => p === "NA" ? -1 : PH.indexOf(p), "rank");
var DISCLAIMER = "Registry counts only (ClinicalTrials.gov, sponsor-reported). Not a forecast and not investment advice.";
function makeLandscapeTools({ getJSON: getJSON2, isoDay: isoDay2, tickerMatch: tickerMatch2, secNames: secNames2, clamp: clamp2 }) {
  const phaseKey = /* @__PURE__ */ __name((ps) => {
    const p = (ps || []).filter((x) => x !== "NA");
    return p.length ? p[p.length - 1] : (ps || [])[0] || "NA";
  }, "phaseKey");
  const adv = /* @__PURE__ */ __name((a, extra = []) => {
    const out = [...extra];
    if (a.industry_only !== false) out.push("AREA[LeadSponsorClass]INDUSTRY");
    if (Array.isArray(a.phases) && a.phases.length) {
      const bad = a.phases.filter((p) => !PH.includes(String(p).toUpperCase()));
      if (bad.length) throw new Error(`unknown phase(s) ${bad.join(", ")}; use ${PH.join(", ")}`);
      out.push("(" + a.phases.map((p) => `AREA[Phase]${String(p).toUpperCase()}`).join(" OR ") + ")");
    }
    return out.join(" AND ");
  }, "adv");
  const query = /* @__PURE__ */ __name((cond, statuses, a, extra, fields, n, countOnly = false) => {
    const q = new URLSearchParams({ format: "json", pageSize: String(n), countTotal: "true", "query.cond": cond, "filter.overallStatus": statuses });
    const f = adv(a, extra);
    if (f) q.set("filter.advanced", f);
    if (fields) q.set("fields", fields);
    if (countOnly) q.set("fields", "NCTId");
    return `${CT}?${q}`;
  }, "query");
  const needCond = /* @__PURE__ */ __name((a) => {
    const c = String(a.condition || "").trim();
    if (c.length < 2) throw new Error("condition is required, e.g. 'obesity' or 'NASH'");
    return c.slice(0, 120);
  }, "needCond");
  async function landscape(a) {
    const cond = needCond(a), today = isoDay2(0);
    const newDays = Math.max(7, Math.min(+a.new_days || 180, 730)), stopDays = Math.max(7, Math.min(+a.stopped_days || 180, 1095));
    const readDays = Math.max(7, Math.min(+a.readout_days || 180, 1095)), top = clamp2(a.top_sponsors, 100, 25);
    const fields = "NCTId,BriefTitle,Phase,LeadSponsorName,LeadSponsorClass,OverallStatus,StudyFirstPostDate,PrimaryCompletionDate,PrimaryCompletionDateType,EnrollmentCount,WhyStopped,LastUpdatePostDate";
    const actUrl = query(cond, ACTIVE, a, [], fields, 1e3);
    const stopUrl = query(cond, STOPPED, a, [`AREA[LastUpdatePostDate]RANGE[${isoDay2(-stopDays)},${today}]`], fields, 200);
    const [act, stop] = await Promise.all([getJSON2(actUrl), getJSON2(stopUrl)]);
    let names = null;
    if (a._sec !== false) try {
      names = await secNames2();
    } catch {
      names = null;
    }
    const rows = (act?.studies || []).map((s) => {
      const p = s.protocolSection || {}, st = p.statusModule || {}, sp = p.sponsorCollaboratorsModule?.leadSponsor || {};
      return {
        nct_id: p.identificationModule?.nctId,
        title: p.identificationModule?.briefTitle,
        phase: phaseKey(p.designModule?.phases),
        sponsor: sp.name || "unknown",
        sponsor_class: sp.class || null,
        status: st.overallStatus,
        first_posted: st.studyFirstPostDateStruct?.date || null,
        readout_date: st.primaryCompletionDateStruct?.date || null,
        readout_date_type: st.primaryCompletionDateStruct?.type || null,
        enrollment: p.designModule?.enrollmentInfo?.count ?? null
      };
    });
    const phaseDist = Object.fromEntries(PH.map((p) => [p, 0]));
    for (const r of rows) phaseDist[r.phase] = (phaseDist[r.phase] || 0) + 1;
    const newCut = isoDay2(-newDays), readHi = isoDay2(readDays);
    const by = /* @__PURE__ */ new Map();
    for (const r of rows) {
      const s = by.get(r.sponsor) || { sponsor: r.sponsor, sponsor_class: r.sponsor_class, active_trials: 0, by_phase: {}, highest_phase: null, first_posted_min: null, new_trials: 0, upcoming_readouts: 0, enrollment: 0, nct_ids: [] };
      s.active_trials++;
      s.by_phase[r.phase] = (s.by_phase[r.phase] || 0) + 1;
      s.enrollment += +r.enrollment || 0;
      if (s.highest_phase == null || rank(r.phase) > rank(s.highest_phase)) s.highest_phase = r.phase;
      if (r.first_posted && (!s.first_posted_min || r.first_posted < s.first_posted_min)) s.first_posted_min = r.first_posted;
      if (r.first_posted && r.first_posted >= newCut) s.new_trials++;
      if (r.readout_date && r.readout_date >= today && r.readout_date <= readHi) s.upcoming_readouts++;
      if (s.nct_ids.length < 10) s.nct_ids.push(r.nct_id);
      by.set(r.sponsor, s);
    }
    const sponsors = [...by.values()].map((s) => ({ ...s, new_entrant: !!(s.first_posted_min && s.first_posted_min >= newCut) })).sort((x, y) => (y.by_phase.PHASE3 || 0) - (x.by_phase.PHASE3 || 0) || y.active_trials - x.active_trials || x.sponsor.localeCompare(y.sponsor));
    const shown = /* @__PURE__ */ new Set([...sponsors.slice(0, top), ...sponsors.filter((s) => s.new_entrant).slice(0, top)]);
    for (const s of sponsors) Object.assign(s, shown.has(s) ? tickerMatch2(s.sponsor, names, null) : { ticker: null, ticker_confidence: 0, ticker_method: "not_matched", ticker_company: null });
    const newTrials = rows.filter((r) => r.first_posted && r.first_posted >= newCut).sort((x, y) => y.first_posted.localeCompare(x.first_posted));
    const upcoming = rows.filter((r) => r.readout_date && r.readout_date >= today && r.readout_date <= readHi).sort((x, y) => x.readout_date.localeCompare(y.readout_date));
    const stopped = (stop?.studies || []).map((s) => {
      const p = s.protocolSection || {}, st = p.statusModule || {};
      return {
        nct_id: p.identificationModule?.nctId,
        title: p.identificationModule?.briefTitle,
        phase: phaseKey(p.designModule?.phases),
        sponsor: p.sponsorCollaboratorsModule?.leadSponsor?.name || null,
        status: st.overallStatus,
        why_stopped: st.whyStopped || null,
        last_update_posted: st.lastUpdatePostDateStruct?.date || null,
        url: `https://clinicaltrials.gov/study/${p.identificationModule?.nctId}`
      };
    }).sort((x, y) => (y.last_update_posted || "").localeCompare(x.last_update_posted || ""));
    const link = /* @__PURE__ */ __name((r) => ({ ...r, url: `https://clinicaltrials.gov/study/${r.nct_id}` }), "link");
    const total = act?.totalCount ?? rows.length;
    return {
      condition: cond,
      as_of: today,
      scope: { statuses: "active (not yet recruiting, recruiting, enrolling by invitation, active not recruiting)", industry_only: a.industry_only !== false, phases: a.phases || "all" },
      totals: {
        active_trials: total,
        analysed_trials: rows.length,
        truncated: total > rows.length,
        sponsors: by.size,
        new_entrant_sponsors: sponsors.filter((s) => s.new_entrant).length,
        new_trials: newTrials.length,
        upcoming_readouts: upcoming.length,
        recently_stopped: stopped.length
      },
      phase_distribution: phaseDist,
      sponsors: sponsors.slice(0, top),
      new_entrants: sponsors.filter((s) => s.new_entrant).slice(0, top).map((s) => ({ sponsor: s.sponsor, ticker: s.ticker, ticker_confidence: s.ticker_confidence, first_posted: s.first_posted_min, active_trials: s.active_trials, highest_phase: s.highest_phase, nct_ids: s.nct_ids })),
      new_trials: newTrials.slice(0, 25).map(link),
      upcoming_readouts: upcoming.slice(0, 25).map(link),
      recently_stopped: stopped.slice(0, 25),
      windows_days: { new: newDays, stopped: stopDays, readouts: readDays },
      definitions: { new_entrant: `sponsor whose earliest ACTIVE trial in this condition was first posted within ${newDays} days (older completed/stopped trials are not checked)`, phase: "highest phase of each trial (PHASE1/PHASE2 counts as PHASE2)", readout: "primary completion date (ESTIMATED dates often slip)" },
      verified_as_of: (/* @__PURE__ */ new Date()).toISOString().replace(/\.\d+Z$/, "Z"),
      source_url: actUrl,
      provenance: SRC,
      disclaimer: DISCLAIMER
    };
  }
  __name(landscape, "landscape");
  async function momentum(a) {
    const raw = Array.isArray(a.conditions) ? a.conditions : String(a.conditions || "").split(",");
    const conds = [...new Set(raw.map((c) => String(c).trim()).filter((c) => c.length >= 2))].slice(0, 8);
    if (!conds.length) throw new Error("conditions is required: 1-8 conditions, e.g. ['obesity','NASH','Alzheimer disease']");
    const today = isoDay2(0), nd = Math.max(30, Math.min(+a.new_days || 90, 365));
    const count = /* @__PURE__ */ __name(async (u) => (await getJSON2(u))?.totalCount ?? 0, "count");
    const out = await Promise.all(conds.map(async (c) => {
      const [active, ph3, starts, stops] = await Promise.all([
        count(query(c, ACTIVE, a, [], null, 1, true)),
        count(query(c, ACTIVE, { ...a, phases: ["PHASE3"] }, [], null, 1, true)),
        count(query(c, ACTIVE, a, [`AREA[StudyFirstPostDate]RANGE[${isoDay2(-nd)},${today}]`], null, 1, true)),
        count(query(c, STOPPED, a, [`AREA[LastUpdatePostDate]RANGE[${isoDay2(-nd)},${today}]`], null, 1, true))
      ]);
      return {
        condition: c,
        active_trials: active,
        active_phase3: ph3,
        new_trials: starts,
        recently_stopped: stops,
        phase3_share: active ? +(ph3 / active).toFixed(3) : 0,
        new_trial_rate: active ? +(starts / active).toFixed(3) : 0
      };
    }));
    for (const r of out) r.momentum = r.active_trials ? +(100 * (r.new_trials + 0.5 * r.active_phase3 - r.recently_stopped) / r.active_trials).toFixed(1) : 0;
    out.sort((x, y) => y.momentum - x.momentum);
    return {
      as_of: today,
      window_days: nd,
      industry_only: a.industry_only !== false,
      conditions: out,
      formula: "momentum = 100 x (new_trials + 0.5 x active_phase3 - recently_stopped) / active_trials; counts from ClinicalTrials.gov totalCount",
      verified_as_of: (/* @__PURE__ */ new Date()).toISOString().replace(/\.\d+Z$/, "Z"),
      source_url: CT,
      provenance: SRC,
      disclaimer: DISCLAIMER
    };
  }
  __name(momentum, "momentum");
  const common = {
    industry_only: { type: "boolean", default: true, description: "Only industry lead sponsors (default true); false adds academic, NIH and other sponsors." },
    phases: { type: "array", items: { type: "string", enum: PH }, description: "Only trials in these phases (default all)." }
  };
  return {
    condition_landscape: {
      noEnrich: true,
      description: "Inspect one disease area: every sponsor with active trials, grouped by phase, plus new entrants, newly posted trials, upcoming primary completions, and recently stopped trials. Primary completion dates are sponsor-reported and often slip. Every record includes source_url, verified_as_of, and verify_hash. Read-only. Not medical or investment advice.",
      inputSchema: { type: "object", properties: {
        condition: { type: "string", description: "Condition or disease, free text (ClinicalTrials.gov query.cond), e.g. 'obesity', 'NASH', 'ALS'." },
        ...common,
        new_days: { type: "integer", default: 180, maximum: 730, description: "Window for new trials and new-entrant sponsors (days back from today)." },
        stopped_days: { type: "integer", default: 180, maximum: 1095, description: "Window for recently suspended/terminated/withdrawn trials (days back)." },
        readout_days: { type: "integer", default: 180, maximum: 1095, description: "Window for upcoming primary completion dates (days ahead)." },
        top_sponsors: { type: "integer", default: 25, maximum: 100, description: "Maximum sponsors to list (1-100), most Phase 3 trials first." }
      }, required: ["condition"] },
      run: landscape
    },
    condition_momentum: {
      noEnrich: true,
      description: "Compare 1-8 disease areas by trial activity: active trials, active Phase 3, newly posted trials, and recently stopped trials, plus a documented momentum score. Highest score first. Registry counts only. Every result includes source_url and verified_as_of. Read-only. Not medical or investment advice.",
      inputSchema: { type: "object", properties: {
        conditions: { type: "array", items: { type: "string" }, maxItems: 8, description: "Conditions to compare, e.g. ['obesity','NASH','Alzheimer disease'] (max 8)." },
        ...common,
        new_days: { type: "integer", default: 90, maximum: 365, description: "Window in days for newly posted and recently stopped trials (30-365)." }
      }, required: ["conditions"] },
      run: momentum
    }
  };
}
__name(makeLandscapeTools, "makeLandscapeTools");


export { makeLandscapeTools };
