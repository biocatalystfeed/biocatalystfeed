// Usage: node test/wave2.mjs [base_url]
// Checks hosted tool count, Wave 2 names, cash_runway absence, and live drug/target lookups.
const base = (process.argv[2] || "http://127.0.0.1:8787") + "/mcp";
const rpc = async (method, params) => (await (await fetch(base, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) })).json());
const listed = (await rpc("tools/list", {})).result.tools;
const names = listed.map(t => t.name);
console.log("tools:", names.length, names.join(", "));
if (names.length !== 30) throw new Error("expected 30 hosted tools, got " + names.length);
if (!names.includes("drug_program_lookup") || !names.includes("programs_by_target")) throw new Error("Wave 2 tools missing");
if (names.includes("cash_runway")) throw new Error("cash_runway must stay off the hosted endpoint");
for (const t of listed) {
  if (!/^(Find|Track|Inspect|Verify|Compare)\b/.test(t.description)) throw new Error(t.name + " description must start with Find/Track/Inspect/Verify/Compare");
}
const call = async (name, args) => {
  const r = await rpc("tools/call", { name, arguments: args });
  if (r.result?.isError) throw new Error(name + ": " + r.result.content[0].text);
  return r.result.structuredContent.result;
};
const sema = await call("drug_program_lookup", { query: "semaglutide", max_trials: 3 });
console.log("drug_program_lookup", sema.canonical_name, sema.identifiers?.open_targets_id, sema.identifiers?.rxcui, sema.verify_hash);
if (!/semaglutide/i.test(sema.canonical_name || "")) throw new Error("expected semaglutide");
if (!sema.source_url || !sema.verify_hash) throw new Error("missing provenance");
const brand = await call("drug_program_lookup", { query: "Ozempic", max_trials: 2 });
console.log("brand lookup", brand.canonical_name, brand.trade_names);
if (!/semaglutide/i.test(brand.canonical_name || "")) throw new Error("Ozempic should resolve to semaglutide");
const bad = await rpc("tools/call", { name: "drug_program_lookup", arguments: { query: "x" } });
if (!bad.result?.isError) throw new Error("short query should error");
const glp = await call("programs_by_target", { target: "GLP1R", min_phase: "PHASE3", limit: 5, max_trials: 1 });
console.log("programs_by_target", glp.target_symbol, glp.returned, glp.programs?.[0]?.canonical_name, glp.programs?.[0]?.verify_hash);
if (glp.target_symbol !== "GLP1R" || !glp.programs?.length) throw new Error("GLP1R programs missing");
const antibody = await call("programs_by_target", { target: "PCSK9", modality: "Antibody", limit: 4, max_trials: 1 });
console.log("PCSK9 antibodies", antibody.returned, antibody.programs?.map(p => p.canonical_name));
if (!antibody.programs?.length) throw new Error("PCSK9 antibody programs missing");
const unknown = await rpc("tools/call", { name: "programs_by_target", arguments: { target: "NOTAREALGENE123" } });
if (!unknown.result?.isError) throw new Error("unknown target should error");
const cash = await rpc("tools/call", { name: "cash_runway", arguments: { company: ["VKTX"] } });
if (!cash.error && !cash.result?.isError) throw new Error("cash_runway should be unknown on hosted endpoint");
console.log("wave2 ok");
