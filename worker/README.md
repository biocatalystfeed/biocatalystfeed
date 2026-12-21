# BioCatalystFeed hosted MCP endpoint (Cloudflare Worker)

Stateless MCP server over Streamable HTTP at `/mcp`, with per-IP rate limiting (30 req/min) via a SQLite-backed Durable Object per IP
(free plan; the Rate Limiting binding did not enforce in production). Built-in read-only tools: 30 hosted tools, including the original
ClinicalTrials.gov / openFDA / PubMed / Federal Register set, hosted-only `paper_retraction_check`, `condition_landscape` and
`condition_momentum`, REMS / Health Canada submissions / FDA recalls, Wave 1 promotions (`sponsor_pipeline`, `company_profile`,
Orange Book, Purple Book, orphan designations, EMA, Health Canada NOCs, licensing deal terms), and Wave 2 drug-program tools
(`drug_program_lookup`, `programs_by_target`). `cash_runway` is not offered. Version `0.4.12`.
`GET`/`HEAD` `/favicon.ico` redirects to `https://biocat.ai/favicon.ico`.
Setting `UPSTREAM_MCP_URL` turns it into a thin rate-limiting proxy in front of a full Python BCF server. Watch/snapshot tools
(local SQLite state) are not offered on the hosted endpoint.

Bulk sources: REMS and Health Canada SUR already read `https://biocat.ai/data/hosted/{rems,hc-sur}.json`. Wave 1 uses the same
pattern for Health Canada NOCs (`hc-noc.json`, required: live tables are ~49 MB) and as a fallback for Purple Book, orphan
designations and EMA. Build snapshots with `python scripts/build_hosted_snapshots.py --out DIR`. Orange Book uses the openFDA
JSON API and requires at least one filter. Wave 2 tools call Open Targets GraphQL, RxNorm, NCI Thesaurus and ClinicalTrials.gov
with timeouts and one retry on 429/5xx. Hosted `programs_by_target` caps `limit` at 12 and attaches at most 3 trials per program
so PD-1-scale targets stay within Worker CPU and subrequest limits. Clinical-report dumps from Open Targets are not requested.

    npm install
    npx wrangler dev            # local, no account needed
    node test/smoke.mjs         # initialize, tools/list, tools/call, 60-request burst (expect 429s)
    node test/wave1.mjs         # 30-tool list, cash_runway absent, sample Wave 1 calls
    node test/wave2.mjs         # drug_program_lookup + programs_by_target live checks
    node test/deals.mjs         # offline licensing_deal_terms bare-call and SEC 5xx tests
    node test/favicon.mjs       # GET/HEAD /favicon.ico redirect
    CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... npx wrangler deploy   # do not deploy from this 0.4.12 review PR

Free plan: 100k requests/day, 10 ms CPU/request (I/O wait is not counted). Production is served at https://mcp.biocat.ai/mcp.
