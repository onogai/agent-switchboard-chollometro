# R1 implementation notes
Baseline CR: revision 2, 5b9f48c. Fork: 7d928ba. 
SDK inspected: modelcontextprotocol/python-sdk v1.26.0, FastMCP constructor, tool(structured_output=False), custom_route, streamable_http_app and streamablehttp_client. Stateless JSON transport; wrap the ASGI router lifespan (rather than a per-MCP-session lifespan) to own one AsyncClient for the entire server. No I/O at import/discovery.
Risks: live GraphQL/session and HTML behavior, merchant redirects and Core schema normalization require empirical validation. SDK adds titles/defaults and an optional nullable minTemp schema; errors are MCP tool errors, not handwritten JSON-RPC errors. No output schema/structured content intended. Number input preserved; integral limits converted to integers for GraphQL.

## Self-review — 2026-12-07

Reviewed implementation at `a02401ccc79c42d91659c8c0294087b42c8aa7b3`, with test-only follow-up `4101ba3a66a5c137a69cb738b401418511ded8bf`. Read the pinned legacy client, search, URL cleaner, TOON and MCP registration against the Python provider, serializers and server, plus manifest, Compose, tests and dependencies.

| CR requirement | Assessment |
|---|---|
| R1 | Meets design: native SDK, stateless HTTP, one Uvicorn Python process; ASGI lifespan owns pooled AsyncClient; lazy lock-protected session initialization; no custom RPC. |
| R2 | GraphQL fields/variables, HTML parsing including fallback, query options, ordering, temperature/null/expired handling and redirect cleaning match representative baseline behavior. Finite timeouts and bounded redirects. No new access route. Live compatibility demonstrated on hosted x64 and ARM64. |
| R3 | Five names, Spanish descriptions, argument names/types/defaults and annotations checked against source. Text-only JSON/TOON, no output schema or structuredContent. SDK-generated titles, explicit numeric defaults, nullable optional minTemp and standard tool errors are deliberate differences. Legacy JSON field order/whitespace and permissive invalid-input coercion are not byte-for-byte promises. Core consumer compatibility remains unverified. |
| R4 | Manifest and Compose preserve source ID, endpoint, private network, host UID/GID, config mount, read-only filesystem, tmpfs, dropped capabilities, restart policy and no host port. Local health check and bounded shutdown. Core install remains unverified. |
| R5 | No R2/R3 scope creep, CLI, database, gateway, watcher, new tools or Task changes. Three small runtime modules. MIT and exact source references retained. |

No confirmed functional regression identified in this self-review. It is not an independent review or release approval.

### Acceptance evidence

- A1/A2: five unit tests and one container-based suite (multiple MCP calls, exact fixture results, error paths, concurrent clients, restart and shutdown). Lima ARM64 at `e79b2753de9e38cd860fd1eb1756d2eb3d659bc1`: 5 passed in 0.10s; offline 1 passed in 3.98s. Earlier permission defect fixed in that commit. Earlier live failure was a test-side await precedence defect, fixed in `fbf701a`.
- A3/A4: at `a02401ccc79c42d91659c8c0294087b42c8aa7b3`, [CI 47865403694](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47865403694) and [live 47865390819](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47865390819) both PASS on hosted Ubuntu 24.04 x64 and ARM64. All five live calls succeeded. Hosted ARM64 replaces manual Lima live acceptance by the agreed testing approach; no different test harness. No provider block observed in those initial runs; subsequent runs below exposed a merchant-specific refusal.
- Follow-up test-only commit `4101ba3a66a5c137a69cb738b401418511ded8bf` checks input types/defaults and requires nonempty live search results and a valid resolved URL distinct from the original visit endpoint. [CI 47887833114](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47887833114), [live 47887818929](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47887818929). CI PASS on both architectures. Live FAIL on both architectures: current first hot deal 2105652 redirects successfully through Chollometro and an affiliate intermediary to www.skyscanner.net, whose referral endpoint responds HTTP 403 without Location. Hot/detail/comments succeeded; search was not reached. Prior complete live run remains valid evidence for its sample, not a guarantee of merchant reachability. This is an observed external refusal; the pinned JS implementation also throws on HTTP error without Location by source inspection, but no live differential run was performed. No bypass or silent retry/skip introduced. A3 is not unconditionally green; investigate/record as provider limitation during independent review.
- Limitations: no automated differential execution of the old server; representative baseline source/fixture comparison rather than exhaustive parity. Live tests do not establish that every affiliate redirect reaches the final merchant or that every provider field is correct. Image size/idle RAM comparison not measured. No arbitrary coverage or performance target claimed.
- A5: BLOCKED pending staging execution and independent review. No access to a disposable Core shell in this chat; no production action.

### Core replacement/rollback — staging only

Static inspection of Core main `587ccdd2f34b6566ed2030ca8dc5e098f929c2b9` (addon_cli.py): update validates installed origin against metadata and fetches that same repository/ref. There is no supported origin-switch option. Install rejects an existing instance/source ID; uninstall unregisters the source, then archives state (default). Thus uninstall/reinstall is not proof of preserved grants or source metadata. Do not edit installation.json or Git origin ad hoc. This is a cutover limitation, not a defect in the Python provider.

Use a disposable existing Core installation with the same version as the target environment; take a VM snapshot before the replacement experiment. Verify baseline fork main is still `7d928ba604e2dab2fe67b1eb378ce7ed443abd0a` and candidate branch HEAD is the intended SHA before proceeding (installer --ref accepts a branch/tag, not an arbitrary SHA). Using the test root only:

1. Install baseline via `./switchboard --state-root "$ROOT" addon install https://github.com/onogai/chollometro-cli.git --ref main`. Verify logical source chollometro, five discovered tools, existing test profile grants and a representative get_deal(format="json") through Core, using a current thread ID. Record source ID, approvals, grant and route.
2. With snapshot available, run `./switchboard --state-root "$ROOT" addon uninstall chollometro --dry-run` and inspect the plan; then uninstall without purge using `--yes` on staging only. Install candidate via `./switchboard --state-root "$ROOT" addon install https://github.com/onogai/agent-switchboard-chollometro.git --ref feat/python-reimplementation-r1`.
3. Check installed commit, discovery, URL, five normalized contracts, approvals/grants and actual routed MCP detail call. Record what survives or requires explicit recreation. Verify denied access for an ungranted test profile. Do not assume automatic permission migration.
4. Restore the pre-replacement VM snapshot and verify baseline origin/commit, approvals/grants and routed call again. Record rollback evidence. No production Task or change.

Independent review should focus on CR R1–R5/A1–A5, real contract regressions, lifecycle, request/redirect semantics and tests rather than new features. Keep the PR unmerged pending review and A5. Production cutover requires separate authorization.

## Independent review follow-up — 2026-12-08

[Independent review](python-reimplementation-r1-code-review.md) approved architecture, no P0/P1. The approved follow-up is implemented at `fbcb785bcf2f612588a15f54f2150480da5b7782`:
- F1: explicit GraphQL thread:null produces successful JSON text null; missing field and invalid shape still fail; TOON null is an explicit tool error. Unit and container regression checks.
- F2: HTTP status error identifies the actual response host, without full URL. Tests exercise external 403 without Location and existing Location fallback. No redirect behavior change or refusal bypass.
- T1: live checks report per-tool PASS/FAIL; search runs independently of other checks, and any failure fails the suite. Detail/comments/URL checks require a current hot deal ID and report BLOCKED if hot fails. Verify representative detail price, description, status and expiration types.
- T2/T3 deferred by agreement. No architecture, deployment or tool schema changes.
- Candidate [CI 48036935527](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48036935527), [live 48036925678](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48036925678). CI PASS on x64 and ARM64 (unit + offline container). Live FAIL on both architectures solely on clean_url: store.epicgames.com HTTP 403 (actual host now reported); hot_deals, get_deal, get_comments and search_deals all PASS, including strengthened search/detail checks. Logs confirm search executes despite merchant failure. Earlier successful live URL sample remains historical evidence; current external refusal is not hidden or bypassed. A3 remains mixed, requiring explicit acceptance of the external limitation or a successful current sample before release.
- A5 still requires disposable Core staging execution, including grants and rollback. No merge or production changes.

## R1 acceptance decision — 2026-12-08

The owner accepts the observed external merchant HTTP 403 responses as a known A3 limitation. No further R1 resolver changes or attempts to bypass refusals. Prior live success and deterministic regression tests establish the tested URL-resolution behavior; no universal merchant reachability is claimed. Any optimization to avoid an unnecessary merchant request is a separate R2 design question. A5 staging integration/rollback remains open; no merge or production cutover authorized by this decision.
