# Change Request — Chollometro R1: Python reimplementation

Status: proposed, revision 1.  
Baseline: [upstream gek0v/chollometro-cli @ 56892d8](https://github.com/gek0v/chollometro-cli/tree/56892d88183c6fcef2834abe7873393f1e43c4a6), version 0.3.2; [Switchboard fork @ 7d928ba](https://github.com/onogai/chollometro-cli/tree/7d928ba604e2dab2fe67b1eb378ce7ed443abd0a).  
Scope: replacement of the existing managed Chollometro add-on, before agent-oriented optimization and autonomous monitoring.

## 1. Goal

Build a small, independent Python service implementing the five existing read-only Chollometro MCP tools. Replace Node.js, the CLI, handwritten JSON-RPC and Supergateway with native Streamable HTTP using FastMCP. Preserve the current observable behavior so that existing Switchboard consumers, particularly the production `chollometro-hot-multi-step` Task, can migrate without modification.

The old fork is a reference implementation, not a dependency or a branch to keep synchronized. Reuse its proven data acquisition and parsing behavior; do not port unrelated CLI functionality. Preserve the original MIT copyright and permission notice in LICENSE, and record the source repositories and exact baseline commits in the README. Future useful upstream fixes may be ported manually.

## 2. Requirements

**R1 — Minimal architecture and lifecycle.** One Python server process, native FastMCP Streamable HTTP, one application-owned asynchronous HTTP client (prefer httpx) with connection pooling and lifecycle-managed cleanup. Prefer stateless MCP transport if compatible with Core. No custom RPC, gateway, subprocess or application-level MCP session manager. Keep the tool layer thin and the provider client independent of MCP. No network I/O during import or tool discovery. Inspect the selected SDK's actual lifecycle, result and transport interfaces before implementation; pin reproducible dependencies.

**R2 — Provider behavior.** Port the baseline's GraphQL hot deals, detail and comments queries, HTML search and merchant URL resolution. Preserve search page/filter semantics, ordering, price/null handling, temperature filtering, expiration state and URL normalization. Use one client/session implementation rather than duplicating network logic. Preserve ordinary anonymous session/cookie handling; initialize lazily, coordinate concurrent initialization, use finite HTTP timeouts, surface provider failures clearly and avoid unbounded retries. Verify actual live compatibility before claiming parity. If the provider rejects access, report it; no new evasion mechanisms or alternate access routes.

**R3 — Core MCP compatibility.** Preserve the five names, existing input parameter names/types, required/optional semantics, defaults, descriptions and explicit read-only/non-destructive/open-world annotations. Use the pinned fork's `src/lib/mcp.ts`, `src/lib/toon.ts`, `src/types/index.ts` and provider implementation as the authoritative contract:

| Tool | Parameters (defaults) | Result |
|---|---|---|
| `chollometro_hot_deals` | `limit` (15), `minTemp` (optional), `format` (toon) | Deal list |
| `chollometro_search_deals` | `query` (required), `page` (1), `hideExpired` (true), `format` (toon) | Search results |
| `chollometro_get_deal` | `threadId` (required), `format` (toon) | Deal detail |
| `chollometro_get_comments` | `threadId` (required), `limit` (20), `format` (toon) | Comments |
| `chollometro_clean_url` | `threadId` (required) | Plain merchant URL |

For the first four tools retain both `json` and `toon` and the existing text content envelope, field names, null/optional semantics and meaningful TOON layout (including existing 500-character detail description limit). Do not silently add structuredContent, introduce a new output schema, or redesign formats in R1. SDK-generated schema differences and standard MCP error envelope differences are acceptable only if documented and demonstrated compatible with Core and consumers; do not reproduce protocol bugs to achieve byte-for-byte equality. Core-injected correlation fields are not provider parameters.

**R4 — Managed add-on.** Keep logical add-on/source ID `chollometro`, schema-2 manifest, anonymous MCP authentication, private add-on network, port 8777 and path `/mcp`, and the existing read-only config mount required by the baseline installer. Preserve non-root UID/GID, read-only filesystem, temporary writable directory, dropped capabilities, no-new-privileges, restart policy and no published host port. Use a simple health check with no external network call and bounded graceful shutdown. No persistent application state, credentials, Node.js or Supergateway in the final runtime image. Follow current Core installer conventions; flag any required deviations.

**R5 — Scope and simplicity.** No CLI/TUI, favorites, standalone watcher, Telegram, webhooks, scanner, database, checkpoints, event bus or subscriptions. No new tools, batching, projections, compact schema redesign, RSS or Task changes. Avoid generic abstractions, speculative scaling, and new dependencies without a concrete need. Keep separate provider client/parsing, serialization and MCP registration only where useful. Do not retain the old project inside the new repository.

## 3. Acceptance

- **A1 — Contract parity:** capture the five baseline tool schemas from the old server or pinned source; compare candidate tools/list and representative calls, including both formats, omitted optional parameters, empty search/list, null price and expired deal, comment limits, URL output and errors. Test the production Task's exact `get_deal(format="json")` usage. Record any semantic differences; no incompatible changes.
- **A2 — Deterministic tests:** fixtures/mocks for GraphQL, HTML search and URL resolution; verify session initialization/reuse under concurrent calls, timeout/failure handling, no duplicate initialization, and clean shutdown. Test through actual native MCP HTTP, not solely direct Python functions. Offline CI must not depend on Chollometro availability.
- **A3 — Build and deployment:** reproducible Python dependencies, tests, Docker build and HTTP smoke test in CI. Install the candidate using Core in Lima ARM64; verify discovery of exactly five tools, read-only annotations, independent MCP client sessions, restart/health, private networking, and one Python server process. Confirm absence of Node.js and Supergateway. Record image size and idle RAM against old add-on if comparable; no arbitrary performance target.
- **A4 — Live acceptance:** exercise all five tools using real public data on Lima; check valid Chollometro IDs/URLs, representative prices/status/description, search and comments. Compare with baseline when feasible, allowing normal live data changes. Test an equivalent Chollometro Task analysis in isolation with delivery and RSS ACK disabled or mocked; no production checkpoint or Telegram effects. Record exact candidate SHA, evidence and any upstream limitations.
- **A5 — Cutover readiness:** document how to stage and replace the old add-on while keeping logical source ID, grants and Task configuration; verify rollback procedure and flag any installer limitation. Independent code review and Lima acceptance precede separately authorized production cutover. No production changes during R1 implementation.

## 4. Subsequent stages (out of scope)

- **R2 — Agent-oriented API:** compact structured output, batch detail retrieval, field/description limits, fewer HTTP and inference calls. Revisit RSS URL availability separately and measure actual token usage and recommendation quality before changing the production Task.
- **R3 — Monitoring:** autonomous scanner, durable state, deduplication, checkpoints, subscriptions and event-triggered Tasks. Reuse established Switchboard patterns only as needed; do not build their infrastructure in R1.

## 5. Implementation guidance

Start by reviewing the pinned baseline source and existing Switchboard Python HTTP add-ons. Record selected FastMCP interface and any parity risks (especially live provider compatibility and text result envelopes) before coding. Work on a feature branch; keep this initial CR and the later acceptance report reviewable. If live behavior differs from the baseline or the existing installer cannot replace the add-on safely, report the discrepancy rather than widening the scope silently.
