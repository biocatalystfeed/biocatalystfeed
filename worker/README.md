# BioCatalystFeed hosted MCP endpoint (Cloudflare Worker)

Stateless MCP server over Streamable HTTP at `/mcp`, with per-IP rate limiting (30 req/min) via a SQLite-backed Durable Object per IP
(free plan; the Rate Limiting binding did not enforce in production). Built-in read-only tools: 28 hosted tools, including the original
ClinicalTrials.gov / openFDA / PubMed / Federal Register set, hosted-only `paper_retraction_check`, `condition_landscape` and
`condition_momentum`, REMS / Health Canada submissions / FDA recalls, and Wave 1 promotions (`sponsor_pipeline`, `company_profile`,
Orange Book, Purple Book, orphan designations, EMA, Health Canada NOCs, licensing deal terms). `cash_runway` is not offered.
Setting `UPSTREAM_MCP_URL` turns it into a thin rate-limiting proxy in front of a full Python BCF server. Watch/snapshot tools
(local SQLite state) are not offered on the hosted endpoint.

Bulk sources: REMS and Health Canada SUR already read `https://biocat.ai/data/hosted/{rems,hc-sur}.json`. Wave 1 uses the same
pattern for Health Canada NOCs (`hc-noc.json`, required: live tables are ~49 MB) and as a fallback for Purple Book, orphan
designations and EMA. Build snapshots with `python scripts/build_hosted_snapshots.py --out DIR`. Orange Book uses the openFDA
JSON API and requires at least one filter.

    npm install
    npx wrangler dev            # local, no account needed
    node test/smoke.mjs         # initialize, tools/list, tools/call, 60-request burst (expect 429s)
    node test/wave1.mjs         # 28-tool list, cash_runway absent, sample Wave 1 calls
    CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... npx wrangler deploy   # do not deploy from this Wave 1 review PR

Free plan: 100k requests/day, 10 ms CPU/request (I/O wait is not counted). Production is served at https://mcp.biocat.ai/mcp.
