# Switchboard Chollometro
Independent Python implementation of the five legacy read-only MCP tools plus batch details. Native FastMCP Streamable HTTP on port 8777, /mcp. No CLI, database, scanner or gateway. See [R1 CR](docs/change-requests/python-reimplementation-r1.md).

Reference: [gek0v/chollometro-cli 56892d88183c6fcef2834abe7873393f1e43c4a6](https://github.com/gek0v/chollometro-cli/tree/56892d88183c6fcef2834abe7873393f1e43c4a6), v0.3.2; [Switchboard fork 7d928ba604e2dab2fe67b1eb378ce7ed443abd0a](https://github.com/onogai/chollometro-cli/tree/7d928ba604e2dab2fe67b1eb378ce7ed443abd0a). Original MIT notice retained.

## Batch details (R2)

`chollometro_get_deals(threadIds=["123","456"])` returns one compact JSON text result with full plain-text descriptions and item-level errors in input order. Up to 50 IDs, at most 200,000 serialized characters; an oversized result is an explicit tool error, never truncated. The add-on groups distinct IDs in sequential GraphQL alias queries of at most 30; no pagination, merchant fetch or cache. See [R2 CR](docs/change-requests/agent-api-r2.md).

## Tests (Linux Python 3.12 and Docker, same commands on Lima ARM64)
```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-test.txt
python -m pytest -q tests/test_unit.py
CHOLLOMETRO_TEST_MODE=offline python -m pytest -q tests/test_http.py
# Explicitly opt in to live external calls:
CHOLLOMETRO_TEST_MODE=live python -m pytest -q tests/test_http.py
```
Offline tests stage only the required test fixtures/entrypoint in a temporary directory with explicit read permissions and mount it read-only in the test container; the production image excludes tests. Tests bind only an ephemeral loopback port and remove the container in finally. Live tests use the unmodified production entrypoint. Health is local and does not contact the provider.

## GitHub Actions

CI runs unit and deterministic Docker/MCP integration on hosted Linux x64 and ARM64 for PRs and pushes to main. No duplicate feature-branch push CI; no live provider dependency.

Live integration is separate, explicitly opt-in: use Actions → Live integration → Run workflow (available once the workflow is on main), or include `[live-test]` in the head commit message of a push to a feat/, fix/ or refactor/ branch. Both hosted architectures run the same live suite without credentials. A skipped live job is not acceptance evidence. If a hosted IP is rejected, record the failure and run the same test from Lima; do not introduce a bypass. No runner or installation on production is required.

## Staging and release
Use the schema-2 manifest with the current Core installer in a disposable environment. Verify source ID chollometro, existing grants, routing, six tools and get_deal(format="json"). Record whether the installer supports changing repository origin for an existing managed add-on. Before any separately authorized production cutover, verify replacement and rollback on staging (restore previous pinned origin/commit and source registration, or restore the pre-cutover VM snapshot). Do not run a production Task as a smoke test. Independent review, successful ARM64 offline/live tests and Core smoke are release gates.
