# Switchboard Chollometro
Independent Python implementation of the five legacy read-only MCP tools plus batch details. Native FastMCP Streamable HTTP on port 8777, /mcp. No CLI, database, scanner or gateway. See [R1 CR](docs/change-requests/python-reimplementation-r1.md).

Reference: [gek0v/chollometro-cli 56892d88183c6fcef2834abe7873393f1e43c4a6](https://github.com/gek0v/chollometro-cli/tree/56892d88183c6fcef2834abe7873393f1e43c4a6), v0.3.2; [Switchboard fork 7d928ba604e2dab2fe67b1eb378ce7ed443abd0a](https://github.com/onogai/chollometro-cli/tree/7d928ba604e2dab2fe67b1eb378ce7ed443abd0a). Original MIT notice retained.

## Batch details (R2)

`chollometro_get_deals(threadIds=["123","456"])` returns one compact JSON text result with full plain-text descriptions and item-level errors in input order. Up to 50 IDs, at most 200,000 serialized characters; an oversized result is an explicit tool error, never truncated. The add-on groups distinct IDs in sequential GraphQL alias queries of at most 30; no pagination, merchant fetch or cache. See [R2 CR](docs/change-requests/agent-api-r2.md).

## Native deployment (R1.3)

Integrated: `./switchboard addon install https://github.com/onogai/agent-switchboard-chollometro.git`
from the Switchboard checkout. Approve the required tools and grants in Manager.
Standalone: clone with `git clone --recurse-submodules https://github.com/onogai/agent-switchboard-chollometro.git`,
then run `./install_standalone.sh` as a non-root Docker operator. After
updates, run `git submodule update --init --recursive`.

Both entry points use the same pinned Shared deployment helpers. Integrated
deployment publishes no host port. Standalone listens at
`http://127.0.0.1:8777/mcp` and defaults to
`$HOME/.local/share/switchboard-addons/chollometro`.
The existing read-only config directory is retained; the application needs
no database or credential. Production migration is handled separately.

Run `SWITCHBOARD_TEST_DEPLOYMENT_DOCKER=1 python3 tests/smoke_deployment.py`
on an isolated Docker host for the real installer and local MCP checks.
The existing offline fixture suite exercises successful provider calls; the
unmodified deployed server is tested using discovery and local validation only.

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
The native R1.3 package does not support the legacy installer. Core acceptance
uses the pinned package on a disposable Docker host. Production cutover and
preservation of existing grants are handled separately by the Switchboard
migration procedure. Live external checks remain separate and opt-in.
