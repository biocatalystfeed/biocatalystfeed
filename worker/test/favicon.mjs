// Usage: node test/favicon.mjs [origin]
// GET and HEAD /favicon.ico must redirect to the public site icon.
const origin = (process.argv[2] || "http://127.0.0.1:8787").replace(/\/$/, "");
const want = "https://biocat.ai/favicon.ico";

for (const method of ["GET", "HEAD"]) {
  const r = await fetch(origin + "/favicon.ico", { method, redirect: "manual" });
  const loc = r.headers.get("location");
  if (![301, 302].includes(r.status)) throw new Error(`${method} /favicon.ico status ${r.status}, expected 301 or 302`);
  if (loc !== want) throw new Error(`${method} /favicon.ico Location ${loc}, expected ${want}`);
  console.log(method, r.status, loc);
}
console.log("favicon ok");
