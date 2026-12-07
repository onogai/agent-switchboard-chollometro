# Change Request — Chollometro R1: Python reimplementation

Status: proposed, revision 2.  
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

## 3. Testing and acceptance

All functional tests belong to this repository and run independently of Switchboard Core. Lima is an ARM64 execution environment, not a separate test framework or acceptance suite. Use the same automated test commands in CI, local development and Lima.

- **A1 — Unit tests:** fixtures/mocks for GraphQL, HTML search and merchant URL resolution; verify request construction, parsing, normalization, serialization, session initialization/reuse under concurrent calls, timeouts and provider failures. Reuse fixtures between test levels.
- **A2 — Standalone integration tests:** build and start the real add-on container, wait for readiness, call its native Streamable HTTP endpoint using a standard Python MCP SDK client, and clean up containers/networks even on failure. Mock only the external provider HTTP boundary (prefer httpx MockTransport and a test-only injection/entrypoint); exercise the real MCP server, provider client and serializers. Keep mock plumbing out of the production runtime/configuration. No external provider calls, Core installation, agent inference, RSS or Telegram dependency in the deterministic suite. Compare tools/list and representative results with the pinned baseline, including exactly five tool names, read-only annotations, both formats, omitted optional parameters, empty search/list, null price and expired deal, comment limits, URL output, errors and the production Task's exact `get_deal(format="json")` call. Verify independent MCP client sessions, concurrent initialization, health, restart and graceful shutdown. Confirm one Python server process and absence of Node.js/Supergateway. Document any compatible schema/error-envelope differences. Use the same suite in CI and on Lima ARM64; no separate Lima functional runbook.
- **A3 — Live integration tests:** explicitly invoked repository tests against the same production add-on image and real Chollometro, using the same direct HTTP MCP client. Exercise all five tools with current public data; check valid IDs/URLs, representative prices/status/description, search and comments. Compare against the old baseline where feasible, allowing normal live data changes. No dependence on fixed live offers or production checkpoint/Telegram side effects. Keep live tests out of mandatory offline CI; run them on Lima before release and record upstream limitations rather than masking failures.
- **A4 — CI and evidence:** pin reproducible dependencies; run unit and deterministic container integration suites in CI. Provide documented, simple commands for each suite, including opt-in live tests. Record exact candidate SHA, test results on ARM64, and comparable image size/idle RAM where available; no arbitrary performance target.
- **A5 — Core integration and cutover readiness:** a short separate smoke test verifies installation/staging, discovery, existing source ID, grants/permissions, routing and a representative MCP call through Core. Verify replacement and rollback procedure; flag installer limitations. Do not repeat the functional suite or run an agent Task merely to demonstrate add-on functionality. Independent code review, successful repository tests (including ARM64 and live integration) and the Core smoke test precede separately authorized production cutover. No production changes during R1 implementation.

## 4. Subsequent stages (out of scope)

- **R2 — Agent-oriented API:** compact structured output, batch detail retrieval, field/description limits, fewer HTTP and inference calls. Revisit RSS URL availability separately and measure actual token usage and recommendation quality before changing the production Task.
- **R3 — Monitoring:** autonomous scanner, durable state, deduplication, checkpoints, subscriptions and event-triggered Tasks. Reuse established Switchboard patterns only as needed; do not build their infrastructure in R1.

## 5. Implementation guidance

Start by reviewing the pinned baseline source and existing Switchboard Python HTTP add-ons. Record selected FastMCP interface and any parity risks (especially live provider compatibility and text result envelopes) before coding. Work on a feature branch; keep this CR, repository test commands and the later test results reviewable. If live behavior differs from the baseline or the existing installer cannot replace the add-on safely, report the discrepancy rather than widening the scope silently.
