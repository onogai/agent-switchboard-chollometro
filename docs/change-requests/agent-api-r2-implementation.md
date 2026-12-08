# R2 implementation and acceptance evidence

Candidate: `3d61373999b6875fe5eaa66d675ec2beda2d50ac`. Change Request: [agent-api-r2.md](agent-api-r2.md), revision 2. Stacked [PR #2](https://github.com/onogai/agent-switchboard-chollometro/pull/2) targets the R1 feature branch to isolate the R2 diff.

## Self-review

- R1 (batch contract): one new read-only text-only MCP tool, `chollometro_get_deals(threadIds)`. Fixed compact JSON projection, nullable upstream values and full plain-text descriptions. Input order and duplicates preserved; duplicate upstream requests eliminated. No changes to the five legacy handlers or serializers. Alias-level errors/null/missing/mismatched IDs produce an item error; query-level errors fail the tool without retry. No provider error payload is exposed in individual errors. No new dependencies.
- R2 (emergency bounds): schema/provider reject empty or oversized input, provider rejects whitespace-only IDs, serializer enforces 200,000 Unicode characters including all JSON metadata and errors. No silent truncation/pagination.
- R3 (provider): reuse the R1 request, session and lifecycle. One shared GraphQL response helper; legacy graphql() still rejects any nonempty errors. Batch uses the tested field projection, bound variables and at most 30 distinct IDs per sequential request. No fallback/retry, merchant fetch or cache. Checks each returned ID explicitly, including the observed upstream behavior of returning an unrelated thread for a missing ID.
- Deliberate design choices: text-only compact JSON avoids a second structured representation; no claim about Core/runner context savings yet. Reject external/malformed offer URLs rather than invent a URL. HTML cleanup uses existing BeautifulSoup, removes script/style and collapses whitespace; it is not an exact rendering engine and does not guarantee preservation of layout or non-textual image content.

## Acceptance

[CI 48155654495](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48155654495):
- x64: 7 unit tests PASS (0.12 s); standalone Docker/MCP suite PASS (15.72 s).
- ARM64: 7 unit tests PASS (0.15 s); standalone Docker/MCP suite PASS (18.54 s).
- Unit tests cover null/zero projection, HTML/entities and long Unicode description, exact 200,000-character boundary and rejection at 200,001, deduplication and order, 50-ID chunking (30+20), mismatched/missing/null and scoped/unscoped GraphQL errors. Container tests cover six schemas, unchanged legacy behavior, mixed results, oversized response, invalid input and 50-ID retrieval, restart and shutdown.

[Live integration 48155629189](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48155629189):
- x64 PASS (20.12 s), ARM64 PASS (20.52 s); all six tools passed including merchant URL for the sampled deal.
- Both architectures observed the same three current deals. Three individual JSON detail calls made 3 upstream GraphQL POSTs and returned 51,641 characters total. One batch detail call made 1 GraphQL POST and returned 18,963 characters (63.28% smaller). Test validates IDs, titles and merchant names against individual detail results and counts real POST requests from container logs.
- Earlier probe showed 30 aliases work and 50 fail the upstream query complexity bound. End-to-end 50-ID behavior is validated with deterministic mocks, not a 50-ID production live test. Alias-specific error handling is mocked; the upstream mismatch was observed live in the probe.

## Remaining work

Independent review; Core staging/discovery/grants/route and R1 rollback gates; RSS URL strategy and controlled Task comparison (actual inference turns/tokens, latency, recommendation quality). The live experiment measures HTTP count and serialized characters, not actual inference token savings or production latency. No merge, production deployment, Task changes, RSS changes or production ACK/delivery. R1 external merchant HTTP 403 remains an accepted provider limitation despite the successful current sample.

## Independent review follow-up — 2026-12-08

[Independent review](agent-api-r2-code-review.md): architecture approved; no P0/P1. The two localized P2 findings were addressed in `0e23597f2f67f0dc88d89fe12b9e70b27766e0c9`:
- Plain-text description extraction now separates block/list/line-break elements rather than every text node. Adjacent inline coupon/price fragments retain their original spacing; regression checks cover these examples.
- Live merchant smoke distinguishes an explicit external HTTP 403 from unexpected errors (including Chollometro's own 403). It reports the external limitation without making R2 batch acceptance depend on merchant access. Deterministic container checks exercise successful URL resolution, external refusal and upstream refusal. Runtime URL resolver unchanged.
- Optional additional chunk/error tests deferred by agreement; existing coverage retained. No contract, batching, dependency or deployment changes.

[CI 48163166034](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48163166034): 7 unit tests and offline Docker/MCP suite PASS on x64 and ARM64. [Live 48163153507](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48163153507): all six checks PASS on both architectures. Current sample of three deals: 3 -> 1 GraphQL requests; 12,536 -> 8,164 characters (34.9% smaller); different offer sample from previous run, not a paired comparison between candidates. No live merchant refusal in this run; classification verified by mocks.

R2 implementation and independent review follow-up complete. Core staging and rollback, release authorization and controlled Task/RSS experiment remain separate. No merge or production changes.
