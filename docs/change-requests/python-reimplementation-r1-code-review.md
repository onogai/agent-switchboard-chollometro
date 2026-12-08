# Independent code review — R1 Python reimplementation

Date: 2026-12-07. PR [#1](https://github.com/onogai/agent-switchboard-chollometro/pull/1), branch `feat/python-reimplementation-r1`.
Reviewed head: `bc2e3eef0f64957be444514a1a72d3792c109f24`; CR revision 2 at `5b9f48c1db2b1b706b2a632d0a52fe6f8a951c0a`.
Reference: pinned fork `onogai/chollometro-cli@7d928ba604e2dab2fe67b1eb378ce7ed443abd0a`.

## Verdict

Architecture approved; minor changes and acceptance gates remain. No P0/P1 implementation defect identified. Recommend resolving the two small findings below before release and improving live test reporting, without redesigning the service. A5 is a genuine cutover blocker; A3 has mixed evidence, not an unconditional pass. Keep the PR unmerged pending the agreed release gates. No production changes or runtime/test code changes made in this review.

## Confirmed findings (source inspection)

### F1 — P2: JSON detail changes null-result semantics

`chollometro/provider.py:167-172`, `chollometro/server.py:50-56`; baseline `src/lib/client.ts` getDealDetail and `src/lib/mcp.ts` get_deal.

For a successful GraphQL response `{"data":{"thread":null}}` with no GraphQL errors, the old client returns null, and JSON mode produces a successful single text content item containing `null`. The new provider rejects the null before serialization and produces an MCP tool error. This is a concrete observable difference for a valid GraphQL nullable result, not a JSON-RPC envelope difference. A removed/unavailable thread between discovery and detail is a relevant monitoring scenario; frequency of this exact live response is not established (provider may instead return GraphQL errors). TOON already failed for a null detail in the baseline.

Recommendation: preserve successful JSON null for an explicitly null thread (distinguish missing field/invalid shape and real GraphQL errors), or explicitly agree/document the changed not-found contract and verify current consumers handle it. Add a small fixture regression test for the chosen behavior. Do not introduce a domain error hierarchy.

### F2 — P2: merchant HTTP error is attributed to the wrong service

`chollometro/provider.py:129-136,191-202`. All status errors are labeled "Chollometro HTTP <status>", including the final response of an external merchant redirect. This is not hypothetical: both repeat live logs show a 403 from www.skyscanner.net, yet MCP returns "Chollometro HTTP 403". The error status and propagation are correct; the attribution is misleading for diagnosis and agent decisions (R2 clear provider failures).

Recommendation: include the failing response host and status (or distinguish merchant from Chollometro); avoid dumping full tracking URLs or sensitive parameters. Add a mock 302-to-403-without-Location test, asserting an error rather than a fabricated URL, plus a small test for the existing Location fallback. Do not bypass the refusal or retry it indefinitely.

## External limitation, not a regression

Live run [47887818929](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47887818929), jobs 146869583160 (x64) and 146869583695 (ARM64): inspected actual logs. Both reached Chollometro GraphQL three times (200), then deal 2105652 visit endpoint (302), path.chollometro.com (302), skyscanner.pxf.io (301), and www.skyscanner.net referral endpoint (403). The tool returned isError=true. The implementation notes report no Location on the final refusal; the logs establish the failing host and status, not the complete response headers. Legacy `resolveMerchantUrl` also throws for HTTP errors with no Location, by source inspection. No live differential execution was performed, so do not claim identical live behavior from both implementations, or infer the reason for the merchant refusal.

No change to the URL resolver's success criteria, evasion, fallback access route, or unbounded retry is warranted. An external 403 is neither proof of an addon regression nor evidence that all five live tools passed on that run.

## Requirements assessment

| Requirement | Assessment |
|---|---|
| R1 | PASS. `create_app` wraps actual ASGI lifespan, creates a single pooled AsyncClient/Provider, enters SDK lifespan and closes pool on shutdown; stateless native transport, one worker, bounded shutdown, no import/discovery requests by inspection. Async lock and double-check coordinate successful lazy XSRF initialization. No custom RPC/session manager. |
| R2 | Substantially met, F1/F2 above. Hot/detail/comments GraphQL fields and variables match baseline; HTML q/page/hide_expired, DOM and data-vue3 fallback, deduplication, order, null price and temperature formatting, URL tracking keys/nesting and ordinary cookies are preserved for representative data. Finite timeout, five redirects, no retry loop. No evidence of live Chollometro block in repeat logs. |
| R3 | Substantially met, F1. All five names, Spanish descriptions, argument names, required sets, types, effective defaults and three annotations match source. Four tools return str with structured_output=False; fifth returns plain URL. JSON is raw GraphQL data for hot/detail/comments and normalized search rows; TOON layouts and 500-character detail cap match. SDK titles/defaults/nullable minTemp and standard error envelopes are documented; Core compatibility not yet proven. |
| R4 | PASS statically; schema-2 manifest matches baseline, same logical ID/auth/port/path, config mount, private network, host UID/GID, read-only root, tmpfs, caps/no-new-privileges/restart, local health, init, 15s stop grace; no published host port. Runtime is Python only; test container checks process and no node/gateway. Actual Core installation/replacement is A5. |
| R5 | PASS. Three small runtime modules, independent provider, shared HTTP path and formatting helpers, no meaningful duplication, no new features/state/CLI, license and pinned reference links retained. No reason for extra layers, client pools, caches, or changes to Task. |

### Contract-by-contract

| Tool | Source parity |
|---|---|
| hot_deals | limit=15, optional minTemp, format=toon; original truthy minTemp post-limit filter preserved; same fields, order, JSON and TOON. |
| search_deals | query required, page=1, hideExpired=true, format=toon; same provider query and row fields, fallback and primary dedup/order; no client-side expiration re-filter. |
| get_deal | threadId required, format=toon; same GraphQL projection, raw detail JSON including description, same TOON cap; null case F1. |
| get_comments | threadId required, limit=20, format=toon; same GraphQL projection and limit, raw JSON and TOON. |
| clean_url | threadId required, single text URL; same core cleaning keys and nested URL logic, bounded redirects, Location fallback for HTTP status errors; F2 diagnostic. |

All use explicit readOnlyHint=true, destructiveHint=false, openWorldHint=true. Source reviewed: legacy src/lib/{mcp,client,search,url-cleaner,toon}.ts and src/types/index.ts; new provider.py, serialization.py, server.py, manifest, Compose, Dockerfile, requirements, workflows and tests. Invalid argument coercion and serialization whitespace are not defects under CR. Minor URL serialization differences (e.g. JS vs Python percent-encoding) not shown to cause a real consumer regression; no need to reproduce byte-for-byte formatting.

## Tests and CI evidence

Read tests and fixtures, workflow definitions, GitHub job conclusions and selected raw job logs. Did not execute tests independently, access Lima or a disposable Core shell.

| Run | x64 | ARM64 | Evidence |
|---|---|---|---|
| [CI 47865403694](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47865403694) | PASS | PASS | Unit + offline container |
| [Live 47865390819](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47865390819) | PASS | PASS | All five tools on initial sample; logs 1 passed each |
| [CI 47887833114](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47887833114) | PASS | PASS | After test-only strengthening |
| [Live 47887818929](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47887818929) | FAIL | FAIL | External 403; search not reached |
| [CI 47888176567](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/47888176567) | PASS | PASS | Reviewed head PR CI; logs 5 unit + 1 container each |

Initial full live evidence at a02401c; strengthened live test at 4101ba3 (only tests/test_http.py changed); reviewed head bc2e3ee adds implementation notes only. Prior live success remains meaningful for the same runtime code, not for the stronger assertions or every merchant. Earlier Lima ARM64 5+1 pass at e79b275 is recorded in implementation notes, not independently witnessed. Hosted ARM64 is the documented agreed substitute for Lima live acceptance; if that agreement is not considered formal, use identical commands on Lima, not another harness.

| Acceptance | Assessment |
|---|---|
| A1 | Mostly met: fixtures, request construction, concurrent session reuse, initialization retry after timeout, GraphQL and status failures, primary/fallback parsing, formatting. Add targeted cases F1/F2; no broad coverage target. |
| A2 | PASS for tested paths. Real SDK HTTP, two concurrent clients, schema, annotations, formats, JSON detail exact call shape, errors, empty/null-price/expired fixtures, restart/shutdown logs, process/runtime checks. No Core or external access in mock boundary. Test limitations below. |
| A3 | PARTIAL/external limitation. Initial complete live pass, stronger repeat fails both architectures at merchant. Search wasn't exercised in repeat; no unconditional pass. Re-run after small test improvements and record outcomes per tool. |
| A4 | PASS for pinned Python dependency versions, CI, documented commands and exact evidence. Image size/idle RAM not measured; optional where available. Base image tag not digest-pinned; not claiming byte-identical image builds. |
| A5 | BLOCKED. No observed Core install/discovery/grants/route/replacement/rollback. Implementation notes identify installer origin-switch limitation; their staging/snapshot runbook is reasonable. Core implementation not independently re-audited here. |

## Test gaps and optional improvements

- T1 (acceptance evidence, recommended): make live search run independently of merchant failure (at minimum move it before clean_url; preferably separate test result or collect both outcomes without masking failures). Repeat against current public data; record the 403 if it recurs, and do not silently skip failed merchant checks. A successful current sample may demonstrate URL success; explicitly retain refusal evidence and do not claim universal reachability. Existing live checks do not strongly validate status, representative numeric/null price, or URL validity beyond basic fields; add lightweight assertions for promised A3 fields without brittle live snapshots. No new framework.
- T2 (small optional A2 reinforcement): offline concurrency test calls two sessions simultaneously, and unit test counts one homepage request. Container mock does not count requests during discovery or initialization, and tests only standalone docker run rather than managed Compose. Source inspection supports no discovery I/O and application lifetime reuse. If desired, reuse fixture counter/assertion for no homepage before first tool call. Do not duplicate Core smoke in repository tests. Integration fixture removes the container even on failure; no custom network to clean up. One pytest test represents many calls and two full exercises around restart.
- T3 (optional): improve GraphQL error diagnostics if useful (currently generic message, unlike legacy provider errors); no need for a new abstraction. Pin image digest only if exact build reproducibility is needed; measure old/new image/idle RAM when staging is available, not as arbitrary release target.

## Minimal next steps

1. Decide and cover null detail semantics (F1); improve merchant error attribution and fixture coverage (F2).
2. Make live search independent of merchant failure and run existing CI/live matrix again. Record all five outcomes; explicitly assess any remaining external refusal against the agreed A3 gate. No bypass or production calls.
3. Execute existing A5 staging replacement/rollback runbook. Verify normalized schemas, actual profile grants/denial, source ID, routing, JSON detail, and restored baseline; do not assume permissions survive uninstall/reinstall. Authorize production cutover separately.

No independent performance measurements, live legacy differential, actual Core smoke, or local test execution claimed. This review is source-based plus independently inspected GitHub evidence. The report filename and P2 classifications are reviewer choices; runtime changes are outside this review.
