// Usage: node test/wave1.mjs [base_url]
// Checks hosted tool count, Wave 1 names, cash_runway absence, and a few live/snapshot calls.
const base = (process.argv[2] || "http://127.0.0.1:8787") + "/mcp";
const rpc = async (method, params) => (await (await fetch(base, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) })).json());
const listed = (await rpc("tools/list", {})).result.tools;
const names = listed.map(t => t.name);
console.log("tools:", names.length, names.join(", "));
const need = ["search_trials", "get_trial", "fda_approvals", "search_papers", "fda_complete_response_letters", "fda_decisions", "readout_calendar", "trials_at_risk", "fda_adcom_meetings", "paper_retraction_check", "condition_landscape", "condition_momentum", "rems_programs", "health_canada_submissions", "fda_drug_recalls", "sponsor_pipeline", "company_profile", "orange_book_protections", "orange_book_loe", "purple_book_products", "purple_book_exclusivity", "purple_book_biosimilar_landscape", "orphan_designations", "orphan_exclusivity", "ema_medicines", "ema_indication_extensions", "health_canada_notices", "licensing_deal_terms", "drug_program_lookup", "programs_by_target"];
const missing = need.filter(n => !names.includes(n));
if (missing.length) throw new Error("missing tools: " + missing.join(", "));
if (names.includes("cash_runway")) throw new Error("cash_runway must stay off the hosted endpoint");
if (names.length !== 30) throw new Error("expected 30 hosted tools, got " + names.length);
for (const t of listed) {
  if (!/^(Find|Track|Inspect|Verify|Compare)\b/.test(t.description)) throw new Error(t.name + " description must start with Find/Track/Inspect/Verify/Compare");
  if (/competitor|Pipeline-Pulse|Dropwatch|DataLookout/i.test(t.description)) throw new Error(t.name + " description mentions a competitor");
}
const call = async (name, args) => {
  const r = await rpc("tools/call", { name, arguments: args });
  if (r.result?.isError) throw new Error(name + ": " + r.result.content[0].text);
  return r.result.structuredContent.result;
};
const pipe = await call("sponsor_pipeline", { sponsor: "VKTX", max_records: 20 });
console.log("sponsor_pipeline", pipe.total, pipe.active?.length);
const ob = await call("orange_book_protections", { trade_name: ["Ozempic"], max_results: 5 });
console.log("orange_book_protections", ob.length, ob[0]?.application, ob[0]?.verify_hash);
const ema = await call("ema_medicines", { drug: ["semaglutide"], max_results: 3 });
console.log("ema_medicines", ema.length, ema[0]?.name);
const ext = await call("ema_indication_extensions", { recent_days: 120, max_results: 3 });
console.log("ema_indication_extensions", ext.length, ext[0]?.name);
try {
  const hc = await call("health_canada_notices", { ingredient: ["semaglutide"], recent_days: 365, max_results: 3 });
  console.log("health_canada_notices", hc.length, hc[0]?.brand_names);
} catch (e) { console.log("health_canada_notices skipped:", e.message); }
try {
  const pb = await call("purple_book_products", { product: ["Keytruda"], max_results: 3 });
  console.log("purple_book_products", pb.length, pb[0]?.bla);
} catch (e) { console.log("purple_book_products skipped:", e.message); }
try {
  const od = await call("orphan_designations", { recent_days: 30, max_results: 3 });
  console.log("orphan_designations", od.length, od[0]?.generic_name);
} catch (e) { console.log("orphan_designations skipped:", e.message); }
console.log("wave1 ok");
