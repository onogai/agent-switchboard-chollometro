# Independent code review — R2 agent API

Date: 2026-12-08. PR #2. Base feat/python-reimplementation-r1, 0c365dd970f1f7ac79c32401080bb569d4ea94f0; reviewed head 8e67c01b0b6f0e178a7d1f9bbfef47e49c9d2ed9. Runtime candidate 3d61373999b6875fe5eaa66d675ec2beda2d50ac; GitHub compare confirms only the implementation report was added after the tested candidate. Reviewed CR revision 2, implementation report, all nine PR file patches, relevant provider and test context, and actual CI/probe/live job logs. Static review; no independent execution or production changes.

## Verdict

Approve architecture; recommend minor targeted fixes before R2 acceptance. No P0/P1 runtime defects identified. Preserve the existing design. Core staging/discovery/grants/routing, R1 rollback, and controlled production Task experiment remain separate gates.

## Confirmed findings

### P2 — HTML text extraction can insert spaces inside meaningful inline text

chollometro/serialization.py, plain_description: soup.get_text(" ", strip=True) puts a separator between every text node, not only between visible words or block elements. For example, HTML `<p>Código: <strong>ABC</strong>123</p>` becomes "Código: ABC 123" rather than "Código: ABC123"; `19<strong>,99</strong> €` becomes "19 ,99 €". This is a deterministic static reproduction and can alter coupon codes or price conditions; frequency in real offers not established. R1 requires full visible description and meaningful word boundaries. Preserve adjacent inline text while separating block/list/br boundaries, then normalize whitespace. Keep existing BeautifulSoup, no new renderer or dependency. Add small regression fixtures for inline codes/prices, adjacent blocks and br; keep current long Unicode/entity/script/style tests. Not a reason to redesign serialization.

### P2 — Live batch acceptance is still gated by merchant URL access

tests/test_http.py live_checks (approx lines 135–213): check() adds every exception to failures; merchant() is invoked via the same check and final assert not failures fails the entire live suite, even when get_deals passes and the only failure is the previously accepted external merchant HTTP 403. CR explicitly says merchant access must not be a condition for validating the new tool. Current live runs passed all six checks; this is a confirmed test-policy mismatch, not a current runtime failure. Keep the legacy merchant smoke test and explicit failure reporting; distinguish a known external merchant refusal from unexpected regressions and report R2 batch acceptance separately (no blanket suppression of merchant failures). No WAF bypass.

## Requirements and regression review

- R1: one new read-only text-only MCP tool; exact compact projection; null/zero/false preserved; full descriptions except inline-boundary issue above. Relative offer URLs normalized, missing/external URLs null. Deduplication of upstream IDs via dict.fromkeys, reconstruction in original input order including duplicates. Alias errors are isolated; missing/null/invalid/mismatched values yield item errors when the response is otherwise usable. Unscoped errors, transport errors and invalid envelopes fail the whole call; no retry or leaked provider error payload. An entirely empty data object without expected aliases is treated as invalid, consistent with the unit test and query-level no-usable-data rule; explicit null aliases remain valid item results.
- R2: schema min/max 1–50, provider rejects whitespace-only IDs before I/O, count includes duplicates; final compact JSON Unicode length checked against 200,000 inclusive; no silent truncation/pagination. Boundary tested at 200,000 and 200,001.
- R3: bound IDFilter variables, generated aliases only; at most 30 distinct IDs per request, sequential chunks, at most two requests. No merchant fetch, retry, fallback, parallelism, cache or new dependencies. Existing Provider request/session and shared AsyncClient lifecycle reused; session lock unchanged. _graphql_response is a small justified extraction and legacy graphql() still rejects errors or invalid data exactly as before. Legacy handlers/serializers/defaults untouched. Existing contract and deterministic integration checks retained, expanded to six tools.
- Simplicity: no material duplication or unnecessary architecture identified; fixed field projection and explicit reconstruction are proportionate.

## Independently inspected evidence

- CI run 48155654495: jobs 147794151696 (x64) and 147794152078 (ARM64), both success. Logs identify merge of candidate 3d613739 into base 0c365dd9. Seven unit tests pass (0.12/0.15 s); Docker/MCP test passes (15.72/18.54 s).
- Probe run 48153914373, job 147788023417: 2/5/15 aliases passed; mixed zero-ID probe failed ID matching, not transport. Probe run 48154101781, job 147788700495: 75 current distinct IDs; 30 aliases passed (155197 raw characters); 50 failed with query complexity 600 > 500; requested 999999999 returned 2107582. Job success indicates probe executed, not that every attempted query succeeded. Supports conservative 30 limit and exact ID checking.
- Live run 48155629189, jobs 147794064839 (x64) and 147794064226 (ARM64): all six checks PASS, 20.12/20.52 s total suite. Both logs show 3 deals, HTTP 3 -> 1, characters 51641 -> 18963 (63.28% reduction). Test counts actual GraphQL POST log entries and compares IDs/title/merchant on same selected IDs. Evidence is valid for this sample and legacy JSON baseline, not a general token or latency benchmark; two architectures using the same sample do not constitute independent offer diversity. No measured inference savings yet.

## Unverified assumptions / external limitations

- 50-ID public request tested with mocks (30+20), not live; 30 live alias query confirmed. Alias-specific GraphQL error shape tested via fixtures, not observed live. No need to provoke upstream failures.
- Live comparison checks stable identity/title/merchant, not complete semantic description equivalence. Actual occurrence of inline-text issue unknown. Upstream malformed field types outside the tested projection are not demonstrated; do not introduce a generic validation framework.
- Existing merchant HTTP 403 is an external limitation, not an R2 runtime defect; current sample succeeded.
- Core response handling, actual inference context duplication, recommendation quality, and production Task behavior remain unverified and out of scope.

## Optional test improvements (non-blocking)

A compact test for failure of the second chunk after a successful first chunk, and alias error with non-null partial object, would explicitly lock in the already correct control flow. A mixed duplicate crossing the 30-ID boundary may be combined with the existing chunk test. Avoid expanding the test harness or adding live load solely for hypothetical cases.

## Recommendation

Fix the two localized findings, rerun existing CI and opt-in live checks, then accept the add-on implementation subject to existing release gates. Do not change the five legacy contracts, batching strategy, public limits or production Task. No source code changes made by reviewer.
