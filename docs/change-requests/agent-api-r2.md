# Change Request — Chollometro R2: Agent-oriented batch details

Status: draft, revision 1. Baseline: R1 candidate `0c365dd970f1f7ac79c32401080bb569d4ea94f0` (PR #1; R1 Core acceptance remains open).

## Goal

Reduce repeated agent inference and irrelevant response content without losing information required to assess offers. Keep the existing five tools and their observable contracts unchanged. Add one read-only tool for retrieving several deal details in one call.

## Evidence and scope

Eight production Task runs (2026-12-07/08): 23 individual detail calls, 8 RSS article calls; 36 of 37 requested articles had no readable article text. Typical hot RSS task batch is 6–30 offers (12 runs, not a proven feed limit); shortlist is 3–5. Six observed JSON detail responses were 1,165–6,888 characters; full HTML descriptions 747–5,961 characters, approximately 332–3,423 characters after rough HTML removal. This is a small sample, not a maximum. Token usage is aggregate across inference turns, not attributable solely to Chollometro.

## R1 — Batch tool

Add `chollometro_get_deals(threadIds: list[str])` (required, 1–50 nonempty thread IDs). Same read-only/non-destructive/open-world annotations as existing tools. Return one entry per input ID, in input order, including duplicates; avoid redundant upstream lookups for duplicate IDs if convenient. No format, field selection, description-length, cursor or page parameters. No changes to the existing five input/output contracts or defaults.

Response is a compact JSON object `{"deals":[...]}`. Successful entries contain exactly the following useful fields: threadId, title, price, nextBestPrice, temperature, merchant (name string or null), voucherCode, isExpired, url (Chollometro offer URL, absolute if relative upstream; null if unavailable), description (plain text or null). Preserve numeric/null and boolean semantics, including zero; do not treat nextBestPrice as verified market price. Do not invent title, merchant, price or URL. Keep full visible description text, preserving meaningful word boundaries; decode entities and remove HTML markup, image/technical attributes, script/style content. No LLM, arbitrary truncation or unrelated metadata. No merchant HTTP calls. Missing ID or item-specific provider failure: entry `{"threadId":"...","error":"..."}`; keep other valid results. A global transport/auth/invalid response failure is a tool error. A successful response with only explicitly missing items is still a valid item-level result. Do not expose full tracking URLs or sensitive request details in errors.

Use compact JSON text only unless actual Core/runner evidence demonstrates a material benefit from structuredContent without duplicate context. No custom transport or output wrappers. Measure actual response size and runner handling; existing RSS events contain both text and structured data, but duplication in inference input is not yet demonstrated.

## R2 — Emergency bounds

Fixed constants: at most 50 input entries, at most 200,000 Unicode characters for the complete serialized JSON result (including metadata and errors). Reject invalid count before provider I/O; reject oversized serialized output as a clear tool error with advice to request fewer IDs. Do not silently drop, truncate or paginate entries or descriptions. No user-adjustable limits or configuration. These are emergency safeguards, not upstream limits.

## R3 — Upstream strategy

First verify GraphQL aliases using actual anonymous public deal IDs and the existing R1 session/client, including a representative batch and missing-ID behavior. Use bound GraphQL variables, never interpolate user IDs into query syntax. Prefer one upstream query if supported and sufficiently reliable; if the provider imposes a smaller batch ceiling, split internally using the observed limit, with no MCP pagination. Handle alias-specific errors without discarding unrelated successful entries. If aliases are unsupported (not merely a transient access refusal), use existing detail method with a small bounded concurrency; choose one strategy based on evidence, not two permanent modes. No WAF bypass, alternate access routes, automatic retries or new cache. Respect access refusals. Keep one shared HTTP client and existing lifecycle.

## Acceptance

- Unit: compact fields and null/zero handling, HTML cleanup with long descriptions and meaningful word boundaries, missing/invalid items, ordered mixed results, duplicate input, exact emergency bounds and no silent truncation. Cover chosen upstream request construction and item/global failure handling.
- Standalone Docker/MCP: six tools, previous five unchanged including JSON-null and TOON behavior; new tool returns valid single compact JSON response, validates input and oversized output, handles mixed success. Reuse existing CI harness x64/ARM64.
- Opt-in live: current public IDs, compare batch with individual detail results on stable fields (allow changing prices/temperature); measure request count and response characters. Report any provider restrictions. Do not make merchant access a condition for validating the new tool; retain R1 external refusal evidence.
- Record baseline and candidate SHA, evidence for strategy, test results and limitations. No production changes. Core staging/discovery/grants/route and R1 rollback remain release gates.

## Follow-on experiment (separate from tool implementation)

RSS source stores URLs, but get_headlines omits them. Compare adding optional include_url versus a selected-ID metadata lookup without article fetch; do not change RSS contracts in this repository. Compare the old and new Task on the same captured headlines/profile and offer data, without Telegram delivery or checkpoint ACK. Record tool/inference turns, total/cached/uncached tokens, latency, recommendation quality and important omitted conditions. No production Task change until reviewed. Scanner, state, checkpoints, subscriptions, webhooks and merchant resolver optimization are out of scope.

## Upstream probe — initial evidence, 2026-12-08

[Run 48153914373](https://github.com/onogai/agent-switchboard-chollometro/actions/runs/48153914373), `bbc931352e364d8381fa34fd867da76120ec6418`: HTTP 200 and matching IDs for 2, 5 and 15 aliases in a single request; raw JSON data respectively 48,860, 57,469 and 117,740 characters. `hot(50)` returned 16 distinct IDs, so 30/50 aliases were not exercised in this run. Mixed valid/zero-ID query returned HTTP 200, no GraphQL errors, but at least one mismatched result; zero is not a valid test of absent-thread semantics. Exact ID verification is required; never pass through an unrelated offer. A second bounded probe uses a large positive ID and current hot/search results to test larger batches and report approximate cleaned sizes. No runtime changes.
